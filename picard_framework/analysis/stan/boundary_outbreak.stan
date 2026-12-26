// Boundary pipeline Stage A: P(outbreak | k, platform, surveillance, dose).
// Bernoulli-logit; k enters as log(k) (introductions). Distinct from the
// norovirus monograph outbreak.stan (dose/VSP-focused, no k index).
// Identifiability (ADV-020, ADV-062, ADV-091, ADV-101):
//   - delta_surveillance carries a zero-sum constraint so
//     alpha_platform[p] - delta_surveillance[s] has no additive gauge invariance.
//   - beta_k is active only when log_k varies across runs (has_log_k_variation == 1);
//     when log_k is constant across rows, beta_k_raw is zero-length so the
//     design matrix stays full column rank.
//   - beta_d is active only when dose_adj varies across runs (has_dose_variation == 1);
//     when dose_adj is constant across rows, beta_d_raw is zero-length so the
//     design matrix stays full column rank.

data {
  int<lower=1> N_runs;
  int<lower=1> P;
  int<lower=1> S;
  array[N_runs] int<lower=0, upper=1> outbreak;
  array[N_runs] int<lower=1, upper=P> platform;
  array[N_runs] int<lower=1, upper=S> surveillance;
  vector[N_runs] log_k;           // log(introductions)
  vector[N_runs] dose_adj;
  real d0;
}

transformed data {
  real log_k_span = max(log_k) - min(log_k);
  int<lower=0, upper=1> has_log_k_variation = (log_k_span > 1e-12) ? 1 : 0;
  vector[N_runs] dose_term = d0 - dose_adj;
  real dose_span = max(dose_term) - min(dose_term);
  int<lower=0, upper=1> has_dose_variation = (dose_span > 1e-12) ? 1 : 0;
}

parameters {
  vector[P] alpha_platform;
  array[has_log_k_variation] real beta_k_raw; // active only when log_k varies across runs
  array[has_dose_variation] real beta_d_raw;  // active only when dose_adj varies across runs
  vector[S - 1] delta_surveillance_raw;       // S-1 free contrasts; zero-sum across S arms
}

transformed parameters {
  real beta_k = 0.0;
  real beta_d = 0.0;
  vector[S] delta_surveillance;
  if (has_log_k_variation == 1) {
    beta_k = beta_k_raw[1];
  }
  if (has_dose_variation == 1) {
    beta_d = beta_d_raw[1];
  }
  if (S == 1) {
    delta_surveillance[1] = 0.0;
  } else {
    delta_surveillance[1:(S - 1)] = delta_surveillance_raw;
    delta_surveillance[S] = -sum(delta_surveillance_raw);
  }
}

model {
  alpha_platform ~ normal(0, 2);
  if (has_log_k_variation == 1) {
    beta_k_raw[1] ~ normal(0, 1);
  }
  if (has_dose_variation == 1) {
    beta_d_raw[1] ~ normal(0, 1);
  }
  if (S > 1) {
    delta_surveillance ~ normal(0, 1);
  }

  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform[platform[r]]
      + beta_k * log_k[r]
      + beta_d * dose_term[r]
      - delta_surveillance[surveillance[r]];
    outbreak[r] ~ bernoulli_logit(logit_p);
  }
}

generated quantities {
  vector[N_runs] pred_outbreak_prob;
  for (r in 1:N_runs) {
    real logit_p =
      alpha_platform[platform[r]]
      + beta_k * log_k[r]
      + beta_d * dose_term[r]
      - delta_surveillance[surveillance[r]];
    pred_outbreak_prob[r] = inv_logit(logit_p);
  }
}
