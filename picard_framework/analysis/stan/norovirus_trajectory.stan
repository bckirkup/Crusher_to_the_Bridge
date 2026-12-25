// Phase-1b norovirus trajectory (Stage B): size | outbreak.
// NegBin2 on per-epoch new_infections with reduce_sum; no N×T transformed params.
// Intended for outbreak-conditioned run sets (hurdle Stage B).
// Identifiability (ADV-020, ADV-062):
//   - f carries a zero-sum constraint (T - 1 free temporal offsets) so
//     alpha_platform[p] + f[t] has no additive level invariance.
//   - gamma_platform carries a zero-sum constraint (P - 1 free slope deviations)
//     so f[t] + gamma_platform[p] * (t / T) has no linear-trend collinearity.
//   - delta_surveillance decomposes across the K_trig arms that actually trigger
//     into an optional shared post-trigger mean (delta_surveillance_mean, active
//     iff the observed per-(run, epoch) trig_on indicator is linearly independent
//     of alpha_platform, f, and gamma_platform * t/T — preserving shared trigger
//     effects under staggered trigger timing including S = 1) plus (K_trig - 1)
//     zero-sum arm contrasts (delta_surveillance_raw). Arms that never trigger
//     are fixed to 0.0 so the design matrix remains full column rank.
//   - beta_d is active only when dose_adj varies across runs (has_dose_variation == 1);
//     when dose_adj is constant across rows, beta_d_raw is zero-length so the
//     design matrix stays full column rank (ADV-091, ADV-062).
//   - eta_vsp is active only when vsp_term varies across (run, epoch) cells;
//     when VSP is constant or inactive, eta_vsp_raw is zero-length.
//   - alpha_platform_centered samples intercepts after platform-specific empirical
//     centering of active dose, time-slope, shared-trigger, and VSP covariates.
//     alpha_platform is recovered through a triangular shear with unit diagonal
//     (det J == 1), preserving the exact priors, likelihood, and posterior.
//   - f is sampled in partially centered scale-mixture coordinates. With
//     lambda = 0.8, f = sigma_f^lambda Q w and f_unit = sigma_f^(lambda-1) Q w;
//     w | sigma_f is normal with scale sigma_f^(1-lambda), so the conditional
//     density includes the exact scale-transformation Jacobian. gamma_platform
//     and triggered delta_surveillance contrasts use orthonormal Helmert
//     coordinates. These transformations preserve exactly the same posterior.

functions {
  // Orthonormal Helmert coordinates for a zero-sum vector. Columns of the
  // implicit matrix Q are mutually orthonormal and orthogonal to the ones
  // vector, so z = Q * x satisfies sum(z) = 0 and z'z = x'x. Sampling x
  // therefore preserves the exact constrained standard-normal density of z
  // while removing the strong coordinate correlations of the contrast shear.
  vector zero_sum_orthonormal(vector x) {
    int m = num_elements(x);
    vector[m + 1] z = rep_vector(0.0, m + 1);
    for (j in 1:m) {
      real scale = sqrt((j * 1.0) * (j + 1));
      real positive = x[j] / scale;
      for (i in 1:j) {
        z[i] += positive;
      }
      z[j + 1] -= x[j] * j / scale;
    }
    return z;
  }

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
      vector alpha_platform_centered,
      real beta_d,
      vector f,
      vector gamma_platform,
      vector delta_surveillance,
      real delta_surveillance_mean,
      real eta_vsp,
      real phi,
      real d0,
      real vsp_ref,
      vector dose_term_mean,
      vector time_fraction_mean,
      vector trig_on_mean,
      vector vsp_term_mean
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
        int p = platform[r];
        real time_fraction = t * 1.0 / T;
        real vsp_term = vsp_on * (1 + vsp_strength);
        real log_lambda =
          alpha_platform_centered[p]
          + beta_d * ((d0 - dose_adj[r]) - dose_term_mean[p])
          + f[t]
          + gamma_platform[p] * (time_fraction - time_fraction_mean[p])
          - delta_surveillance[surveillance[r]] * trig_on
          + delta_surveillance_mean * trig_on_mean[p]
          - eta_vsp * (vsp_term - vsp_term_mean[p])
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
  real f_centering_lambda = 0.8;
  array[N_runs] int run_idx;
  real vsp_min = positive_infinity();
  real vsp_max = negative_infinity();
  real dose_span = max(dose_adj) - min(dose_adj);
  int<lower=0, upper=1> has_dose_variation = (dose_span > 1e-12) ? 1 : 0;
  int<lower=0, upper=1> has_vsp_variation;

  array[S] int arm_trig_count = rep_array(0, S);
  array[P, T] int cell_seen_0 = rep_array(0, P, T);
  array[P, T] int cell_seen_1 = rep_array(0, P, T);
  array[P] int platform_cell_count = rep_array(0, P);
  vector[P] dose_term_sum = rep_vector(0.0, P);
  vector[P] time_fraction_sum = rep_vector(0.0, P);
  vector[P] trig_on_sum = rep_vector(0.0, P);
  vector[P] vsp_term_sum = rep_vector(0.0, P);
  int n_trig_obs = 0;

  for (r in 1:N_runs) {
    run_idx[r] = r;
    int trig_on = 0;
    real vsp_strength = (vsp_threshold[r] <= 0 || vsp_ref <= 0)
      ? 0.0
      : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
    for (t in 1:T) {
      if (trigger_state[r, t] >= 1) {
        trig_on = 1;
      }
      if (trig_on == 1) {
        n_trig_obs += 1;
        arm_trig_count[surveillance[r]] += 1;
        cell_seen_1[platform[r], t] = 1;
      } else {
        cell_seen_0[platform[r], t] = 1;
      }
      real vsp_on = (vsp_threshold[r] < 1.0 && trigger_state[r, t] >= 2) ? 1.0 : 0.0;
      real vsp_term = vsp_on * (1.0 + vsp_strength);
      int p_idx = platform[r];
      platform_cell_count[p_idx] += 1;
      dose_term_sum[p_idx] += d0 - dose_adj[r];
      time_fraction_sum[p_idx] += t * 1.0 / T;
      trig_on_sum[p_idx] += trig_on;
      vsp_term_sum[p_idx] += vsp_term;
      if (vsp_term < vsp_min) {
        vsp_min = vsp_term;
      }
      if (vsp_term > vsp_max) {
        vsp_max = vsp_term;
      }
    }
  }
  vector[P] dose_term_mean = rep_vector(0.0, P);
  vector[P] time_fraction_mean = rep_vector(0.0, P);
  vector[P] trig_on_mean = rep_vector(0.0, P);
  vector[P] vsp_term_mean = rep_vector(0.0, P);
  for (p in 1:P) {
    if (platform_cell_count[p] > 0) {
      dose_term_mean[p] = dose_term_sum[p] / platform_cell_count[p];
      time_fraction_mean[p] = time_fraction_sum[p] / platform_cell_count[p];
      trig_on_mean[p] = trig_on_sum[p] / platform_cell_count[p];
      vsp_term_mean[p] = vsp_term_sum[p] / platform_cell_count[p];
    }
  }
  has_vsp_variation = ((vsp_max - vsp_min) > 1e-12) ? 1 : 0;

  int<lower=0, upper=S> K_trig = 0;
  array[S] int active_arms = rep_array(0, S);
  for (s in 1:S) {
    if (arm_trig_count[s] > 0) {
      K_trig += 1;
      active_arms[K_trig] = s;
    }
  }
  int<lower=0> n_delta_contrast = (K_trig > 1) ? (K_trig - 1) : 0;

  int within_cell_trig_var = 0;
  int n_obs_cells = 0;
  for (p in 1:P) {
    for (t in 1:T) {
      if (cell_seen_0[p, t] == 1 && cell_seen_1[p, t] == 1) {
        within_cell_trig_var = 1;
      }
      if (cell_seen_0[p, t] == 1 || cell_seen_1[p, t] == 1) {
        n_obs_cells += 1;
      }
    }
  }

  int<lower=0, upper=1> has_shared_trigger_ident = 0;
  if (n_trig_obs > 0 && n_trig_obs < N_runs * T) {
    if (within_cell_trig_var == 1) {
      has_shared_trigger_ident = 1;
    } else if (n_obs_cells > 0) {
      int k_base = P + (T - 1) + (P - 1);
      matrix[n_obs_cells, k_base] X_cell = rep_matrix(0.0, n_obs_cells, k_base);
      vector[n_obs_cells] y_cell = rep_vector(0.0, n_obs_cells);
      int row_i = 0;
      for (p in 1:P) {
        for (t in 1:T) {
          if (cell_seen_0[p, t] == 1 || cell_seen_1[p, t] == 1) {
            row_i += 1;
            X_cell[row_i, p] = 1.0;
            if (T > 1) {
              if (t < T) {
                X_cell[row_i, P + t] = 1.0;
              } else {
                for (j in 1:(T - 1)) {
                  X_cell[row_i, P + j] = -1.0;
                }
              }
            }
            if (P > 1) {
              real t_frac = t * 1.0 / T;
              if (p < P) {
                X_cell[row_i, P + (T - 1) + p] = t_frac;
              } else {
                for (j in 1:(P - 1)) {
                  X_cell[row_i, P + (T - 1) + j] = -t_frac;
                }
              }
            }
            y_cell[row_i] = cell_seen_1[p, t] * 1.0;
          }
        }
      }
      vector[min(n_obs_cells, k_base)] sv_base = singular_values(X_cell);
      vector[min(n_obs_cells, k_base + 1)] sv_aug = singular_values(append_col(X_cell, y_cell));
      int rank_base = 0;
      int rank_aug = 0;
      for (j in 1:num_elements(sv_base)) {
        if (sv_base[j] > 1e-9) {
          rank_base += 1;
        }
      }
      for (j in 1:num_elements(sv_aug)) {
        if (sv_aug[j] > 1e-9) {
          rank_aug += 1;
        }
      }
      if (rank_aug > rank_base) {
        has_shared_trigger_ident = 1;
      }
    }
  }
}

parameters {
  vector[P] alpha_platform_centered;
  array[has_dose_variation] real<lower=0> beta_d_raw; // active only when dose_adj varies across runs
  vector[T - 1] f_partial_orthonormal;                // T-1 partially centered orthonormal coordinates
  real<lower=0> sigma_f;
  vector[P - 1] gamma_platform_orthonormal;          // P-1 orthonormal zero-sum coordinates
  array[has_shared_trigger_ident] real delta_surveillance_mean_raw;
  vector[n_delta_contrast] delta_surveillance_orthonormal; // K_trig-1 orthonormal zero-sum coordinates
  array[has_vsp_variation] real<lower=0> eta_vsp_raw; // active only when vsp_term varies across cells
  real<lower=0> phi;
}

transformed parameters {
  vector[P] alpha_platform;
  vector[T] f_unit;
  vector[T] f;
  vector[P] gamma_platform;
  real delta_surveillance_mean = (has_shared_trigger_ident == 1)
    ? delta_surveillance_mean_raw[1]
    : 0.0;
  vector[S] delta_surveillance_contrast = rep_vector(0.0, S);
  vector[S] delta_surveillance = rep_vector(0.0, S);
  real<lower=0> beta_d = 0.0;
  real<lower=0> eta_vsp = 0.0;

  if (T == 1) {
    f_unit[1] = 0.0;
  } else {
    vector[T] f_partial = zero_sum_orthonormal(f_partial_orthonormal);
    f_unit = pow(sigma_f, f_centering_lambda - 1) * f_partial;
  }
  f = sigma_f * f_unit;

  if (P == 1) {
    gamma_platform[1] = 0.0;
  } else {
    gamma_platform = zero_sum_orthonormal(gamma_platform_orthonormal);
  }

  if (K_trig == 1) {
    delta_surveillance[active_arms[1]] = delta_surveillance_mean;
  } else if (K_trig > 1) {
    vector[K_trig] active_contrast = zero_sum_orthonormal(delta_surveillance_orthonormal);
    for (k in 1:K_trig) {
      delta_surveillance_contrast[active_arms[k]] = active_contrast[k];
    }
    for (k in 1:K_trig) {
      int arm = active_arms[k];
      delta_surveillance[arm] = delta_surveillance_mean + delta_surveillance_contrast[arm];
    }
  }

  if (has_dose_variation == 1) {
    beta_d = beta_d_raw[1];
  }
  if (has_vsp_variation == 1) {
    eta_vsp = eta_vsp_raw[1];
  }

  // Exact unit-Jacobian covariate-centering shear. In the block triangular
  // map from centered to original parameters, every diagonal block is I,
  // hence log|det J| = 0 and the original priors below are unchanged.
  for (p in 1:P) {
    alpha_platform[p] = alpha_platform_centered[p]
      - beta_d * dose_term_mean[p]
      - gamma_platform[p] * time_fraction_mean[p]
      + delta_surveillance_mean * trig_on_mean[p]
      + eta_vsp * vsp_term_mean[p];
  }
}

model {
  alpha_platform ~ normal(0, 2);
  if (has_dose_variation == 1) {
    beta_d_raw[1] ~ normal(0, 1);
  }
  if (T > 1) {
    // Same joint f_unit/sigma_f prior in partially centered coordinates;
    // the sigma-dependent normal scale is the exact transformation Jacobian.
    f_partial_orthonormal ~ normal(0, pow(sigma_f, 1 - f_centering_lambda));
  }
  sigma_f ~ exponential(1);
  if (P > 1) {
    gamma_platform ~ normal(0, 1);
  }
  if (has_shared_trigger_ident == 1) {
    delta_surveillance_mean_raw[1] ~ normal(0, 1);
  }
  if (K_trig > 1) {
    for (k in 1:K_trig) {
      delta_surveillance_contrast[active_arms[k]] ~ normal(0, 1);
    }
  }
  if (has_vsp_variation == 1) {
    eta_vsp_raw[1] ~ normal(0, 1);
  }
  phi ~ exponential(1);

  target += reduce_sum(
    trajectory_lpmf, run_idx, grainsize,
    T, new_infections, infected, trigger_state,
    platform, surveillance, dose_adj, vsp_threshold,
    alpha_platform_centered, beta_d, f, gamma_platform, delta_surveillance,
    delta_surveillance_mean, eta_vsp, phi, d0, vsp_ref,
    dose_term_mean, time_fraction_mean, trig_on_mean, vsp_term_mean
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
    int trig_on = 0;
    int cum_inf = 0;
    for (t in 1:T) {
      if (trigger_state[r, t] >= 1) {
        trig_on = 1;
      }
      real I_prev = (t == 1) ? 0 : infected[r, t - 1];
      real vsp_on = (vsp_threshold[r] < 1.0 && trigger_state[r, t] >= 2) ? 1 : 0;
      real vsp_strength = (vsp_threshold[r] <= 0 || vsp_ref <= 0)
        ? 0
        : fmax(0.0, (vsp_ref - vsp_threshold[r]) / vsp_ref);
      int p = platform[r];
      real time_fraction = t * 1.0 / T;
      real vsp_term = vsp_on * (1 + vsp_strength);
      real log_lambda = fmin(
        10.0,
        alpha_platform_centered[p]
        + beta_d * ((d0 - dose_adj[r]) - dose_term_mean[p])
        + f[t]
        + gamma_platform[p] * (time_fraction - time_fraction_mean[p])
        - delta_surveillance[surveillance[r]] * trig_on
        + delta_surveillance_mean * trig_on_mean[p]
        - eta_vsp * (vsp_term - vsp_term_mean[p])
        + log(I_prev + 1)
      );
      int y_sim = neg_binomial_2_log_rng(log_lambda, phi);
      cum_inf += y_sim;
      ppc_new_inf_mean[t] += y_sim * 1.0 / N_runs;
    }
    pred_attack_rate[r] = cum_inf * 1.0 / N_agents[r];
  }
}
