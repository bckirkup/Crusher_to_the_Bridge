// Phase-1b norovirus trajectory (Stage B): size | outbreak.
// NegBin2 on per-epoch new_infections with reduce_sum; no N×T transformed params.
// Intended for outbreak-conditioned run sets (hurdle Stage B).
// Identifiability (ADV-020, ADV-062):
//   - delta_surveillance carries a zero-sum constraint (S - 1 free contrasts) so
//     alpha_platform[p] - delta_surveillance[s] * trig_on has no shift invariance.
//   - f carries a zero-sum constraint (T - 1 free temporal offsets) so
//     alpha_platform[p] + f[t] has no additive level invariance.
//   - gamma_platform carries a zero-sum constraint (P - 1 free slope deviations)
//     so f[t] + gamma_platform[p] * (t / T) has no linear-trend collinearity.
//   - eta_vsp is active only when vsp_term varies across (run, epoch) cells;
//     when VSP is constant or inactive, eta_vsp_raw is zero-length so the design
//     matrix remains full column rank.

functions {
  real trajectory_lpmf(
      array[] int run_idx,
      int start,
      int end,
      int T,
      array[,] int new_infections,
      array[,] int infected,
      array[,] int trigger_state,
      array[] int platform,
      array[] int surveillance,
      vector dose_adj,
      vector vsp_threshold,
      vector alpha_platform,
      real beta_d,
      vector f,
      vector gamma_platform,
      vector delta_surveillance,
      real eta_vsp,
      real phi,
      real d0,
      real vsp_ref
  ) {
    real lp = 0;
    for (i in start:end) {
      int r = run_idx[i];
      int trig_on = 0;
      for (t in 1:T) {
        if (trigger_state[r, t] >= 1) {
          trig_on = 1;
        }
        real I_prev = (t == 1) ? 0 : infected[r, t - 1];
        real vsp_on = (vsp_threshold[r] < 1.0 && trigger_state[r, t] >= 2) ? 1 : 0;
        real vsp_strength = (vsp_threshold[r] <= 0 || vsp_ref <= 0)
          ? 0
          : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
        real log_lambda =
          alpha_platform[platform[r]]
          + beta_d * (d0 - dose_adj[r])
          + f[t]
          + gamma_platform[platform[r]] * (t * 1.0 / T)
          - delta_surveillance[surveillance[r]] * trig_on
          - eta_vsp * vsp_on * (1 + vsp_strength)
          + log(I_prev + 1);
        lp += neg_binomial_2_log_lpmf(new_infections[r, t] | log_lambda, phi);
      }
    }
    return lp;
  }
}

data {
  int<lower=1> N_runs;
  int<lower=1> T;
  int<lower=1> P;
  int<lower=1> S;
  int<lower=1> grainsize;
  array[N_runs] int<lower=1> N_agents;
  array[N_runs] int<lower=1, upper=P> platform;
  array[N_runs] int<lower=1, upper=S> surveillance;
  vector[N_runs] dose_adj;
  vector[N_runs] vsp_threshold;
  array[N_runs] int seed;
  array[N_runs, T] int<lower=0> infected;
  array[N_runs, T] int<lower=0> symptomatic;
  array[N_runs, T] int<lower=0> recovered;
  array[N_runs, T] int<lower=0> new_infections;
  array[N_runs, T] int<lower=0> quarantined;
  array[N_runs, T] int<lower=0, upper=2> trigger_state;
  real d0;
  real vsp_ref;
}

transformed data {
  array[N_runs] int run_idx;
  real vsp_min = positive_infinity();
  real vsp_max = negative_infinity();
  int<lower=0, upper=1> has_vsp_variation;
  for (r in 1:N_runs) {
    run_idx[r] = r;
    real vsp_strength = (vsp_threshold[r] <= 0 || vsp_ref <= 0)
      ? 0.0
      : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
    for (t in 1:T) {
      real vsp_on = (vsp_threshold[r] < 1.0 && trigger_state[r, t] >= 2) ? 1.0 : 0.0;
      real vsp_term = vsp_on * (1.0 + vsp_strength);
      if (vsp_term < vsp_min) {
        vsp_min = vsp_term;
      }
      if (vsp_term > vsp_max) {
        vsp_max = vsp_term;
      }
    }
  }
  has_vsp_variation = ((vsp_max - vsp_min) > 1e-12) ? 1 : 0;
}

parameters {
  vector[P] alpha_platform;
  real<lower=0> beta_d;
  vector[T - 1] f_raw;                              // T-1 free offsets; zero-sum across T epochs
  real<lower=0> sigma_f;
  vector[P - 1] gamma_platform_raw;                 // P-1 free slope deviations; zero-sum across P hulls
  vector[S - 1] delta_surveillance_raw;             // S-1 free contrasts; zero-sum across S arms
  array[has_vsp_variation] real<lower=0> eta_vsp_raw; // active only when vsp_term varies across cells
  real<lower=0> phi;
}

transformed parameters {
  vector[T] f_unit;
  vector[T] f;
  vector[P] gamma_platform;
  vector[S] delta_surveillance;
  real<lower=0> eta_vsp = 0.0;

  if (T == 1) {
    f_unit[1] = 0.0;
  } else {
    f_unit[1:(T - 1)] = f_raw;
    f_unit[T] = -sum(f_raw);
  }
  f = sigma_f * f_unit;

  if (P == 1) {
    gamma_platform[1] = 0.0;
  } else {
    gamma_platform[1:(P - 1)] = gamma_platform_raw;
    gamma_platform[P] = -sum(gamma_platform_raw);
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
}

model {
  alpha_platform ~ normal(0, 2);
  beta_d ~ normal(0, 1);
  if (T > 1) {
    f_unit ~ normal(0, 1);
  }
  sigma_f ~ exponential(1);
  if (P > 1) {
    gamma_platform ~ normal(0, 1);
  }
  if (S > 1) {
    delta_surveillance ~ normal(0, 1);
  }
  if (has_vsp_variation == 1) {
    eta_vsp_raw[1] ~ normal(0, 1);
  }
  phi ~ exponential(1);

  target += reduce_sum(
    trajectory_lpmf, run_idx, grainsize,
    T, new_infections, infected, trigger_state,
    platform, surveillance, dose_adj, vsp_threshold,
    alpha_platform, beta_d, f, gamma_platform, delta_surveillance,
    eta_vsp, phi, d0, vsp_ref
  );
}

generated quantities {
  // Compact summaries only — no y_rep[N,T] (memory bomb at full N).
  vector[N_runs] pred_attack_rate;
  vector[P] platform_risk;
  real vsp_compression;
  vector[T] ppc_new_inf_mean;

  for (p in 1:P) {
    platform_risk[p] = exp(alpha_platform[p]);
  }
  vsp_compression = exp(eta_vsp);

  for (t in 1:T) {
    ppc_new_inf_mean[t] = 0;
  }

  for (r in 1:N_runs) {
    int ever = 0;
    int trig_on = 0;
    for (t in 1:T) {
      if (trigger_state[r, t] >= 1) {
        trig_on = 1;
      }
      real I_prev = (t == 1) ? 0 : infected[r, t - 1];
      real vsp_on = (vsp_threshold[r] < 1.0 && trigger_state[r, t] >= 2) ? 1 : 0;
      real vsp_strength = (vsp_threshold[r] <= 0 || vsp_ref <= 0)
        ? 0
        : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
      real log_lambda =
        alpha_platform[platform[r]]
        + beta_d * (d0 - dose_adj[r])
        + f[t]
        + gamma_platform[platform[r]] * (t * 1.0 / T)
        - delta_surveillance[surveillance[r]] * trig_on
        - eta_vsp * vsp_on * (1 + vsp_strength)
        + log(I_prev + 1);
      int y = neg_binomial_2_log_rng(log_lambda, phi);
      ever += y;
      ppc_new_inf_mean[t] += y;
    }
    if (ever > N_agents[r]) {
      ever = N_agents[r];
    }
    pred_attack_rate[r] = ever * 1.0 / N_agents[r];
  }
  for (t in 1:T) {
    ppc_new_inf_mean[t] /= N_runs;
  }
}
