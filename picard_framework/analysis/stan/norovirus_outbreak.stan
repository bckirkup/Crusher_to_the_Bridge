// Phase-1b norovirus takeoff probability (Stage A / hurdle).
// Bernoulli-logit on run-level takeoff vs fizzle
// (outbreak_occurred := VSP onset while Δ²incidence >= 0; see epidemic_labels).
// Identifiability & sampling geometry (ADV-020, ADV-062, ADV-070, ADV-091):
//   - delta_surveillance carries a zero-sum constraint so
//     alpha_platform[p] - delta_surveillance[s] has no additive gauge invariance.
//   - beta_d is active only when dose_adj varies across runs (has_dose_variation == 1);
//     when dose_adj is constant across rows, (d0 - dose_adj) is collinear with the
//     platform intercepts and beta_d_raw is zero-length so the design matrix stays
//     full rank with zero prior-ridge SD contraction.
//   - eta_vsp is active only when vsp_term varies across runs; when vsp_threshold
//     is constant across rows, vsp_term is collinear with the platform intercepts
//     and eta_vsp_raw is zero-length so the design matrix stays full rank.
//   - alpha_platform_centered samples intercepts centered at the empirical means
//     of active (d0 - dose_adj) and active vsp_term, then recovers alpha_platform
//     via an exact unit-Jacobian shear (det J == 1). This removes the
//     (alpha_platform, beta_d) and (alpha_platform, eta_vsp) likelihood ridges
//     while preserving the exact target posterior and non-vacuous d0 prior-shift
//     behavior.

data {
  int<lower=1> N_runs;
  int<lower=1> P;
  int<lower=1> S;
  array[N_runs] int<lower=0, upper=1> outbreak;
  array[N_runs] int<lower=1, upper=P> platform;
  array[N_runs] int<lower=1, upper=S> surveillance;
  vector[N_runs] dose_adj;
  vector[N_runs] vsp_threshold;   // < 1 => VSP enabled
  real d0;
  real vsp_ref;
}

transformed data {
  vector[N_runs] dose_term = d0 - dose_adj;
  real dose_span = max(dose_term) - min(dose_term);
  int<lower=0, upper=1> has_dose_variation = (dose_span > 1e-12) ? 1 : 0;
  real dose_term_mean = (has_dose_variation == 1) ? mean(dose_term) : 0.0;
  vector[N_runs] dose_term_centered = rep_vector(0.0, N_runs);
  vector[N_runs] vsp_term;
  real vsp_span;
  int<lower=0, upper=1> has_vsp_variation;
  real vsp_term_mean;
  vector[N_runs] vsp_term_centered;
  if (has_dose_variation == 1) {
    dose_term_centered = dose_term - dose_term_mean;
  }
  for (r in 1:N_runs) {
    real vsp_on = (vsp_threshold[r] < 1.0) ? 1.0 : 0.0;
    real vsp_strength = (vsp_threshold[r] <= 0.0 || vsp_ref <= 0.0)
      ? 0.0
      : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
    vsp_term[r] = vsp_on * (1.0 + vsp_strength);
  }
  vsp_span = max(vsp_term) - min(vsp_term);
  has_vsp_variation = (vsp_span > 1e-12) ? 1 : 0;
  vsp_term_mean = (has_vsp_variation == 1) ? mean(vsp_term) : 0.0;
  vsp_term_centered = vsp_term - vsp_term_mean;
}

parameters {
  vector[P] alpha_platform_centered;                // covariate-centered platform intercepts
  array[has_dose_variation] real beta_d_raw;        // active only when dose_adj varies across runs
  vector[S - 1] delta_surveillance_raw;             // S-1 free contrasts; zero-sum across S arms
  array[has_vsp_variation] real<lower=0> eta_vsp_raw; // active only when vsp_term varies across runs
}

transformed parameters {
  vector[P] alpha_platform;
  real beta_d = 0.0;
  vector[S] delta_surveillance;
  real<lower=0> eta_vsp = 0.0;
  if (has_dose_variation == 1) {
    beta_d = beta_d_raw[1];
  }
  if (S == 1) {
    delta_surveillance[1] = 0.0;
  } else {
    delta_surveillance[1:(S - 1)] = delta_surveillance_raw;
    delta_surveillance[S] = -sum(delta_surveillance_raw);
  }
  if (has_vsp_variation == 1) {
    eta_vsp = eta_vsp_raw[1];
  }
  alpha_platform = alpha_platform_centered
    - beta_d * dose_term_mean
    + eta_vsp * vsp_term_mean;
}

model {
  // Exact unit-Jacobian shear from alpha_platform_centered -> alpha_platform (log|det J| == 0).
  target += normal_lpdf(alpha_platform | 0, 2);
  if (has_dose_variation == 1) {
    beta_d_raw[1] ~ normal(0, 1);
  }
  if (S > 1) {
    delta_surveillance ~ normal(0, 1);
  }
  if (has_vsp_variation == 1) {
    eta_vsp_raw[1] ~ normal(0, 1);
  }

  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform_centered[platform[r]]
      + beta_d * dose_term_centered[r]
      - delta_surveillance[surveillance[r]]
      - eta_vsp * vsp_term_centered[r];
    outbreak[r] ~ bernoulli_logit(logit_p);
  }
}

generated quantities {
  vector[P] platform_risk;          // inv_logit(alpha_platform)
  vector[N_runs] pred_outbreak_prob;
  real vsp_compression;

  vsp_compression = exp(eta_vsp);
  for (p in 1:P) {
    platform_risk[p] = inv_logit(alpha_platform[p]);
  }
  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform_centered[platform[r]]
      + beta_d * dose_term_centered[r]
      - delta_surveillance[surveillance[r]]
      - eta_vsp * vsp_term_centered[r];
    pred_outbreak_prob[r] = inv_logit(logit_p);
  }
}
