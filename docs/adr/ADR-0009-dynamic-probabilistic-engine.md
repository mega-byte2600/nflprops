# ADR-0009: Dynamic probabilistic engine challenger

Status: Proposed (2026-12-05). Class C model change. No challenger output may
reach the iPhone until it passes the gates below and receives owner approval.

## Decision

Develop a challenger engine that treats an NFL game as a partially observed,
non-stationary stochastic system. The architecture has five layers.

1. A hierarchical Bayesian state-space model represents latent player role,
   team pace, pass tendency, target share, carry share, and availability. It
   partially pools sparse players toward position and team priors.
2. A semi-Markov game model represents possession, score differential, clock,
   field position, down-distance regime, and game script. State holding times
   are modeled explicitly because drive and play durations are not memoryless.
3. Sequential Monte Carlo updates latent states as new weekly observations,
   injuries, depth charts, and market context arrive. Effective sample size and
   resampling diagnostics are mandatory.
4. Conditional outcome distributions produce complete predictive distributions.
   Count markets use hurdle or negative-binomial families when supported.
   Yardage markets compare structured mixtures, quantile models, and conditional
   normalizing flows. Multivariate dependence compares the existing copula with
   vine, attentional-copula, and flow challengers.
5. Adaptive calibration and distribution-free interval checks protect coverage
   under drift. The released probability remains blocked when calibration or
   sample-size gates fail.

## Why this structure

Physics and engineering forecasting separate the latent system state, its
transition law, the observation process, and uncertainty propagation. NFL games
have the same modeling needs at a smaller scale. Player role is latent and
changes over time. Opportunity is constrained by game state. Outcomes are
non-Gaussian, zero-inflated, heavy-tailed, and dependent.

The design keeps interpretable statistical models as the production baseline.
Neural operators, diffusion models, and distribution-to-distribution networks
remain research challengers because the NFL sample is small relative to the
systems where those methods are strongest.

## Promotion gates

A challenger is promoted per market only when rolling-origin evaluation shows
all of the following against projection v2 and the strongest simple baseline.

- Positive Brier skill with a player-clustered 95% interval above zero.
- Lower CRPS for the complete predictive distribution.
- Calibration gap within 2 percentage points or an interval containing zero.
- Empirical 80% interval coverage from 77% through 83%, reported with width.
- No material degradation in log loss, tail coverage, or subgroup reliability.
- At least 50 players and 1,000 player-games in the final untouched test window.
- Reproducible data vintage, feature cutoff, seed, parameters, and model version.

Model complexity is accepted only when the improvement survives multiple recent
seasons and an ablation shows which state or transition feature created it.

## Evaluation ladder

1. Projection v2 and recalibrated historical-hit baselines.
2. Dynamic generalized linear state-space model.
3. Semi-Markov opportunity model coupled to player shares.
4. Rao-Blackwellized particle filter for online role and availability updates.
5. Conditional spline flow for yardage distributions.
6. Attentional copula or conditional flow for joint props.
7. Diffusion or distribution-to-distribution challenger only if the earlier
   models leave a stable, measured residual structure.

## Required scores

Marginal forecasts report Brier score, log loss, CRPS, quantile loss, PIT or
randomized PIT reliability, and interval coverage. Joint forecasts report
energy score and variogram score. Decision value reports de-vigged probability
edge and closing-line value only after real market prices are available.

## Research basis

- Particle methods for nonlinear, non-Gaussian state-space inference
  https://arxiv.org/abs/1412.8695
- Adaptive conformal inference for dependent multi-step forecasts
  https://arxiv.org/abs/2409.14792
- Transformer-attentional copulas for multivariate forecasting
  https://arxiv.org/abs/2202.03528
- Conditional normalizing flows for continuous probabilistic forecasting
  https://arxiv.org/abs/2206.02433
- Diffusion probabilistic forecasting evaluated with CRPS, energy, and
  variogram scores https://arxiv.org/abs/2212.02977
- Distribution-to-distribution forecasting for nonlinear dynamical systems
  https://arxiv.org/abs/2603.25370

## Consequences

The current calibrated model remains the shipping model. Markov, particle,
flow, or diffusion outputs cannot appear in the app based on in-sample fit,
simulation realism, or a single aggregate metric. Every promotion is a small,
reviewed vertical slice with an untouched test season.

