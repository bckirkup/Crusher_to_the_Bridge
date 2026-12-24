// Synthetic-recovery Stage B: attack rate ~ Beta regression.
// dose_adj and density exponent enter as known covariates (pooled ridge test).
// Identifiability (ADV-020, ADV-062, ADV-091):
//   - beta_d is active only when dose_adj varies across runs (has_dose_variation == 1);
//     when dose_adj is constant across rows, beta_d_raw is zero-length so the
//     design matrix stays full column rank.

data {
  int<lower=1> N_runs;
  int<lower=1> P;
  vector<lower=0, upper=1>[N_runs] ar;
  array[N_runs] int<lower=1, upper=P> platform;
  vector[N_runs] dose_adj;
  vector[N_runs] alpha_c;
  real d0;
  real a0;
}

transformed data {
  vector[N_runs] dose_term = d0 - dose_adj;
  real dose_span = max(dose_term) - min(dose_term);
  int<lower=0, upper=1> has_dose_variation = (dose_span > 1e-12) ? 1 : 0;
}

parameters {
  vector[P] alpha_platform;
  array[has_dose_variation] real beta_d_raw; // active only when dose_adj varies across runs
  real beta_alpha;
  real<lower=0> phi;
}

transformed parameters {
  real beta_d = 0.0;
  vector[N_runs] mu;
  if (has_dose_variation == 1) {
    beta_d = beta_d_raw[1];
  }
  for (r in 1:N_runs) {
    real logit_mu =
      alpha_platform[platform[r]]
      + beta_d * dose_term[r]
      + beta_alpha * (alpha_c[r] - a0);
    // Keep Beta shapes away from 0 during warmup.
    mu[r] = fmin(1 - 1e-6, fmax(1e-6, inv_logit(logit_mu)));
  }
}

model {
  alpha_platform ~ normal(0, 2);
  if (has_dose_variation == 1) {
    beta_d_raw[1] ~ normal(0, 1);
  }
  beta_alpha ~ normal(0, 1);
  phi ~ exponential(1);

  for (r in 1:N_runs) {
    ar[r] ~ beta(mu[r] * phi, (1 - mu[r]) * phi);
  }
}

generated quantities {
  vector[N_runs] pred_ar;
  for (r in 1:N_runs) {
    pred_ar[r] = mu[r];
  }
}
