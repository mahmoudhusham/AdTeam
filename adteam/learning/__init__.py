"""The learning loop (§5): ledger, retrieval, real-results calibration, Bayesian priors, playbooks.

Anti-circularity rule: simulation output may only ever become a ``hypothesis``. Only imported
real results can validate or refute a learning or move a prior.
"""
