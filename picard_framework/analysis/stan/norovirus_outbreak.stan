// Phase-1b norovirus takeoff probability (Stage A / hurdle).
// Bernoulli-logit on run-level takeoff vs fizzle
// (outbreak_occurred := VSP onset while Δ²incidence >= 0; see epidemic_labels).
// Identifiability (ADV-020, ADV-062):
//   - delta_surveillance carries a zero-sum constraint so
//     alpha_platform[p] - delta_surveillance[s] has no additive gauge invariance.
//   - eta_vsp is active only when vsp_term varies across runs; when vsp_threshold
//     is constant across rows, vsp_term is collinear with the platform intercepts
//     and eta_vsp_raw is zero-length so the design matrix stays full rank.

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
  vector[N_runs] vsp_term;
  real vsp_span;
  int<lower=0, upper=1> has_vsp_variation;
  for (r in 1:N_runs) {
    real vsp_on = (vsp_threshold[r] < 1.0) ? 1.0 : 0.0;
    real vsp_strength = (vsp_threshold[r] <= 0.0 || vsp_ref <= 0.0)
      ? 0.0
      : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
    vsp_term[r] = vsp_on * (1.0 + vsp_strength);
  }
  vsp_span = max(vsp_term) - min(vsp_term);
  has_vsp_variation = (vsp_span > 1e-12) ? 1 : 0;
}

parameters {
  vector[P] alpha_platform;
  real beta_d;                                      // higher dose_adj => lower risk if beta_d > 0
  vector[S - 1] delta_surveillance_raw;             // S-1 free contrasts; zero-sum across S arms
  array[has_vsp_variation] real<lower=0> eta_vsp_raw; // active only when vsp_term varies across runs
}

transformed parameters {
  vector[S] delta_surveillance;
  real<lower=0> eta_vsp = 0.0;
  if (S == 1) {
    delta_surveillance[1] = 0.0;
  } else {
    delta_surveillance[1:(S - 1)] = delta_surveillance_raw;
    delta_surveillance[S] = -sum(delta_surveillance_raw);
  }
  if (has_vsp_variation == 1) {
    eta_vsp = eta_vsp_raw[1];
  }
}

model {
  alpha_platform ~ normal(0, 2);
  beta_d ~ normal(0, 1);
  if (S > 1) {
    delta_surveillance ~ normal(0, 1);
  }
  if (has_vsp_variation == 1) {
    eta_vsp_raw[1] ~ normal(0, 1);
  }

  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform[platform[r]]
      + beta_d * (d0 - dose_adj[r])
      - delta_surveillance[surveillance[r]]
      - eta_vsp * vsp_term[r];
    outbreak[r] ~ bernoulli_logit(logit_p);
  }
}

generated quantities {
  vector[P] platform_risk;          // inv_logit(alpha)
  vector[N_runs] pred_outbreak_prob;
  real vsp_compression;

  vsp_compression = exp(eta_vsp);
  for (p in 1:P) {
    platform_risk[p] = inv_logit(alpha_platform[p]);
  }
  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform[platform[r]]
      + beta_d * (d0 - dose_adj[r])
      - delta_surveillance[surveillance[r]]
      - eta_vsp * vsp_term[r];
    pred_outbreak_prob[r] = inv_logit(logit_p);
  }
}
