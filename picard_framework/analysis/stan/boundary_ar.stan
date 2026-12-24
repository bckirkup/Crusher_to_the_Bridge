// Boundary pipeline Stage B: attack rate | outbreak ~ Beta regression.
// Mean on logit scale with platform / surveillance / log(k) / dose effects.
// Not the NegBin epidemic-trajectory monograph model.
// Identifiability (ADV-020, ADV-062, ADV-091):
//   - delta_surveillance carries a zero-sum constraint so
//     alpha_platform[p] - delta_surveillance[s] has no additive gauge invariance.
//   - beta_d is active only when dose_adj varies across runs (has_dose_variation == 1);
//     when dose_adj is constant across rows, beta_d_raw is zero-length so the
//     design matrix stays full column rank.

data {
  int<lower=1> N_runs;
  int<lower=1> P;
  int<lower=1> S;
  vector<lower=0, upper=1>[N_runs] ar;   // attack rate in (0,1) after clip
  array[N_runs] int<lower=1, upper=P> platform;
  array[N_runs] int<lower=1, upper=S> surveillance;
  vector[N_runs] log_k;
  vector[N_runs] dose_adj;
  real d0;
}

transformed data {
  vector[N_runs] dose_term = d0 - dose_adj;
  real dose_span = max(dose_term) - min(dose_term);
  int<lower=0, upper=1> has_dose_variation = (dose_span > 1e-12) ? 1 : 0;
}

parameters {
  vector[P] alpha_platform;
  real beta_k;
  array[has_dose_variation] real beta_d_raw; // active only when dose_adj varies across runs
  vector[S - 1] delta_surveillance_raw;      // S-1 free contrasts; zero-sum across S arms
  real<lower=0> phi;                         // Beta precision
}

transformed parameters {
  real beta_d = 0.0;
  vector[S] delta_surveillance;
  vector[N_runs] mu;
  if (has_dose_variation == 1) {
    beta_d = beta_d_raw[1];
  }
  if (S == 1) {
    delta_surveillance[1] = 0.0;
  } else {
    delta_surveillance[1:(S - 1)] = delta_surveillance_raw;
    delta_surveillance[S] = -sum(delta_surveillance_raw);
  }
  for (r in 1:N_runs) {
    real logit_mu =
      alpha_platform[platform[r]]
      + beta_k * log_k[r]
      + beta_d * dose_term[r]
      - delta_surveillance[surveillance[r]];
    mu[r] = inv_logit(logit_mu);
  }
}

model {
  alpha_platform ~ normal(0, 2);
  beta_k ~ normal(0, 1);
  if (has_dose_variation == 1) {
    beta_d_raw[1] ~ normal(0, 1);
  }
  if (S > 1) {
    delta_surveillance ~ normal(0, 1);
  }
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
