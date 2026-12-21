"""Unit tests for the ADV-020 CmdStan backend dispatch helpers."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest


def test_cmdstan_backend_dispatch_forwards_sampling_contract(monkeypatch) -> None:
    """The CmdStan dispatch path preserves the exact sampler contract."""
    from picard_framework.analysis.stan import sbc_harness as sbc

    class FakeModel:
        def __init__(self) -> None:
            self.calls = []

        def sample(self, **kwargs):
            self.calls.append(kwargs)
            return kwargs

    model = FakeModel()
    monkeypatch.setattr(sbc, "_outbreak_cmdstan_model", lambda: model)
    data = {"N_runs": 1}
    result = sbc.fit_outbreak_backend(
        data,
        backend="cmdstan",
        chains=3,
        iter_warmup=11,
        iter_sampling=17,
        seed=99,
        adapt_delta=0.97,
    )
    assert model.calls == [result]
    assert result["data"] is data
    assert result["chains"] == 3
    assert result["parallel_chains"] == 3
    assert result["iter_warmup"] == 11
    assert result["iter_sampling"] == 17
    assert result["seed"] == 99
    assert result["adapt_delta"] == pytest.approx(0.97)
    assert result["show_progress"] is False
    with pytest.raises(ValueError, match="unknown outbreak backend"):
        sbc.fit_outbreak_backend(
            data,
            backend="not-a-backend",
            chains=1,
            iter_warmup=1,
            iter_sampling=1,
            seed=1,
        )


def test_outbreak_cmdstan_model_constructor_is_cached(monkeypatch) -> None:
    """Model construction is lazy and cached without requiring a local toolchain."""
    import cmdstanpy

    from picard_framework.analysis.stan import sbc_harness as sbc

    created = []

    class FakeCmdStanModel:
        def __init__(self, *, stan_file: str) -> None:
            created.append(stan_file)

    monkeypatch.setattr(cmdstanpy, "CmdStanModel", FakeCmdStanModel)
    sbc._outbreak_cmdstan_model.cache_clear()
    try:
        first = sbc._outbreak_cmdstan_model()
        second = sbc._outbreak_cmdstan_model()
    finally:
        sbc._outbreak_cmdstan_model.cache_clear()
    assert first is second
    assert len(created) == 1
    assert created[0].endswith("norovirus_outbreak.stan")


def test_backend_independent_cmdstan_diagnostics_exclude_generated_quantities() -> None:
    """Diagnostic helpers use model parameters, not lp__ or generated quantities."""
    from picard_framework.analysis.stan.sbc_harness import (
        outbreak_fit_divergences,
        outbreak_fit_max_rhat,
        outbreak_fit_min_ess,
    )

    class FakeCmdStanFit:
        def method_variables(self):
            return {"divergent__": np.asarray([0.0, 1.0, 1.0, 0.0])}

        def summary(self):
            rows = {
                "alpha_platform[1]": (1.01, 2000.0, 1800.0),
                "beta_d": (1.00, 1500.0, 1400.0),
                "delta_surveillance_raw[1]": (1.02, 1200.0, 1100.0),
                "eta_vsp_raw[1]": (1.03, 1100.0, 1000.0),
                "eta_vsp": (1.04, 1300.0, 1200.0),
                "lp__": (99.0, 1.0, 1.0),
                "platform_risk[1]": (88.0, 1.0, 1.0),
                "vsp_compression": (77.0, 1.0, 1.0),
            }
            return pd.DataFrame(
                {
                    "R_hat": [row[0] for row in rows.values()],
                    "ESS_bulk": [row[1] for row in rows.values()],
                    "ESS_tail": [row[2] for row in rows.values()],
                },
                index=list(rows),
            )

    fit = FakeCmdStanFit()
    assert outbreak_fit_divergences(fit) == 2
    assert outbreak_fit_max_rhat(fit) == pytest.approx(1.04)
    assert outbreak_fit_min_ess(fit) == pytest.approx(1100.0)
    assert outbreak_fit_min_ess(fit, tail=True) == pytest.approx(1000.0)

    class FakeHmcFit:
        divergences = np.asarray([0.0, 1.0])
        parameter_diagnostics = {
            "beta_d": {"rhat": 1.01, "ess_bulk": 1400.0, "ess_tail": 1200.0},
            "eta_vsp": {"rhat": 1.02, "ess_bulk": 1300.0, "ess_tail": 1100.0},
        }

    hmc_fit = FakeHmcFit()
    assert outbreak_fit_divergences(hmc_fit) == 1
    assert outbreak_fit_max_rhat(hmc_fit) == pytest.approx(1.02)
    assert outbreak_fit_min_ess(hmc_fit) == pytest.approx(1300.0)
    assert outbreak_fit_min_ess(hmc_fit, tail=True) == pytest.approx(1100.0)


