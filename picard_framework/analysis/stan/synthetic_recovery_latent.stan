// Per-vector latent recovery of (dose_adj, alpha_c).
// No free platform FE or free intercept (a free intercept is collinear with
// beta_d_fixed * (d0 - dose_adj), creating a rank-1 nullspace; ADV-020).
// Anchor the baseline log-odds via data-supplied `intercept_fixed` from Stage A
// (mean alpha_platform at the reference density a0). Carry Stage A's density
// main effect beta_alpha_main_fixed*(alpha_c - a0) so off-reference density
// vectors do not dump that level shift into dose_adj. Size-centered log_n_c
// still identifies alpha_c via the interaction term.

data {
  int<lower=1> N_runs;
  array[N_runs] int<lower=0, upper=1> outbreak;
  vector[N_runs] log_n_c;   // log(num_agents) - mean
  real d0;
  real a0;
  real beta_d_fixed;
  real beta_alpha_main_fixed;
  real beta_alpha_size_fixed;
  real intercept_fixed;
}

parameters {
  real dose_adj;
  real<lower=0.2, upper=1.5> alpha_c;
}

model {
  dose_adj ~ normal(d0, 1.5);
  alpha_c ~ normal(a0, 0.35);

  for (r in 1:N_runs) {
    real logit_p =
      intercept_fixed
      + beta_d_fixed * (d0 - dose_adj)
      + beta_alpha_main_fixed * (alpha_c - a0)
      + beta_alpha_size_fixed * (alpha_c - a0) * log_n_c[r];
    outbreak[r] ~ bernoulli_logit(logit_p);
  }
}
