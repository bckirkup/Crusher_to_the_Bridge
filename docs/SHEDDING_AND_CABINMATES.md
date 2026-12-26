# Shedding Variance and Cabin-Mate Parameterization

> **Status:** Implemented. Living summary also in [AGENTS.md](AGENTS.md) caveats.
> Platform cabin layout notes: [PLATFORM_CABIN_REVISION.md](PLATFORM_CABIN_REVISION.md).

## 1. Per-Agent Shedding Variance

### Mechanism
At infection time, each agent draws a persistent shedding multiplier. Most
profiles use a mean-normalized, symmetrically capped log-normal distribution
(`ADV-044`, default `shedding_multiplier_cap_sigma = 2.5`, eliminating the
uncapped `14.17x` arithmetic-mean inflation at `sigma = 1.0` so `E[M] = 1.0000`):
```
z_eff = clip(rng.normal(0, 1), -cap_sigma, cap_sigma)
agent.shedding_multiplier = 10^(z_eff * shedding_variance_log10) / _clipped_lognormal_mean(shedding_variance_log10, cap_sigma)
```
The active COVID arm replaces persistent lognormal host multipliers with
per-positive-day mean-normalized `emission_shape.episodic_burst` under
COVID-LATENT-BURST-01 (the earlier persistent two-class host-emitter mixture
was deleted with no legacy toggle).
A multiplier of 1.0 (the arithmetic mean `E[M] = 1.0000`, **not** the median; under `ADV-044` mean normalization with `cap_sigma = 2.5`, the median multiplier is `1 / _clipped_lognormal_mean(sigma, 2.5)`, i.e., `0.0985` at `sigma = 1.0` and `0.0099` at `sigma = 1.5`) gives the baseline curve value. A multiplier of 10
means 10x higher shedding. A multiplier of 0.1 means 10x lower.

The shedding function becomes:
```
shedding = 10^(curve[days_since_onset] - environmental_faecal_release_log10_g_per_epoch) *
agent.shedding_multiplier
```

### Parameters per pathogen (add to pathogen profile JSON)

Based on published QMRA and epidemiological data:

| Pathogen | shedding_variance_log10 | Source / Rationale |
|---|---|---|
| norovirus_gii4 / norwalk_gi | 1.0 (`cap_sigma = 2.5`) | Shipped in both `active_profiles.json` (`norwalk_gi`) and `edison_10pathogen_profiles.json` (`norovirus_gii4`); Teunis et al. 2015 & Atmar et al. 2008 heterogeneity with `ADV-044` mean normalization (`E[M] = 1.0000`). |
| sars_cov2_resp | — (`emission_shape.episodic_burst`) | Zhou et al. 2023 direct emitted-RNA overdispersion via per-positive-day episodic bursts; see COVID-LATENT-BURST-01. In post-shape theta-normalized campaigns this is an owner-declared viable-source heterogeneity proxy under COVID-SOURCE-PROXY-01, not a measured viable-virus persistence law. |
| influenza_a | 1.0 | Ip et al 2017 (JID): heterogeneity in shedding, ~2 log10 range in peak viral load. Leung et al 2020: aerosol shedding varies ~2 log10 between individuals. |
| measles_virus | 0.8 | Less documented. Moderate variation expected. |
| legionella_pneumophila | 0.5 | Environmental source, not person-to-person shedding. Low individual variation — the exposure is from the water system, not the patient. |
| vibrio_cholerae_parahaemolyticus | 1.0 | Foodborne point-source. Individual susceptibility varies more than shedding. |
| campylobacter_jejuni | 1.0 | Similar to Vibrio — foodborne, moderate shedding variation. |
| clostridioides_difficile | 1.5 | Asymptomatic carriers shed highly variable amounts. Curry et al 2013: carrier shedding ranges >3 log10. |
| andes_hantavirus | 1.0 | Limited data. Moderate assumption. |
| ebola_virus | 1.5 | Extreme viral load variation documented. Towner et al 2004: peak viremia ranges 10^5 to 10^10. |

### Implementation
In `KorkinAgent.infect_with_pathogen()`:
- Apply `emission_shape.episodic_burst` when present on `emission_shape`, otherwise draw a mean-normalized clipped log-normal multiplier via `_draw_shedding_multiplier_entropy()` (`shedding_variance_log10`, `shedding_multiplier_cap_sigma`)
- Store in `inf['shedding_multiplier']`
- In `get_pathogen_shedding()`: `return math.pow(10, curve[idx] - adj) * inf.get('shedding_multiplier', 1.0)`

Default `shedding_variance_log10 = 0.0` preserves backward compatibility (no variance).

## 2. Cabin-Mate Tracking

### Mechanism
At simulation initialization, assign each agent 1-3 cabin-mates based on cabin occupancy:
- Passenger standard cabins: 2 per cabin (1 cabin-mate)
- Passenger family cabins: 3-4 per cabin
- Crew cabins: 2-4 per cabin (shared berths)
- Suites: 2-5 per cabin

### Implementation
In `ShipSimulation._init_agents()` or equivalent:
```python
# Group agents by home_zone (cabin corridor)
agents_by_zone = defaultdict(list)
for agent in agents:
    agents_by_zone[agent.home_zone].append(agent)

# Within each corridor, pair agents into cabins
for zone, zone_agents in agents_by_zone.items():
    cabin_size = get_cabin_size(zone)  # 2 for standard, 3-4 for family/crew
    for i in range(0, len(zone_agents), cabin_size):
        cabin_group = zone_agents[i:i+cabin_size]
        cabin_ids = {a.agent_id for a in cabin_group}
        for a in cabin_group:
            a.cabin_mate_ids = cabin_ids - {a.agent_id}
```

### Transmission modification
In `_pathway_direct_contact()`:
When a target is confined (`_cabin_confinement_active(target)`):
- If shedder is in `target.cabin_mate_ids`: full dose (they share the cabin)
- Else: dose *= 0.01 (minimal hallway encounter through closed door)

Replace the current uniform `confinement_isolation_factor = 0.05` with:
```python
if self._cabin_confinement_active(target):
    if shedder.agent_id in target.cabin_mate_ids:
        pass  # full contact — they share the cabin
    else:
        dose *= 0.01  # near-zero contact through closed door
```

Similarly, a confined SHEDDER only transmits at full rate to cabin-mates:
```python
if self._cabin_confinement_active(shedder):
    if target.agent_id in shedder.cabin_mate_ids:
        pass  # full shedding to cabin-mate
    else:
        dose *= 0.01  # minimal corridor contamination
```

### Cabin size configuration
Add to zone metadata in spatial_layout.json:
```json
{"id": "PC_D6_P_F", "cabin_size": 2, ...}
```
Or derive from zone type:
- Pax_Corridor zones: cabin_size = 2
- Crew_Corridor zones: cabin_size = 3
- Suite-designated zones: cabin_size = 4

### Impact
This makes individual confinement meaningful: a confirmed case confined to their
cabin transmits only to their 1 cabin-mate, not to 59 corridor neighbors.
The HVAC pathway is unaffected — HVAC air reaches all cabins on the corridor
regardless of door state.
