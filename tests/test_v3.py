import numpy as np
import pandas as pd
import pytest

from ml.v3 import NAMES, enrich
from scripts.annotations_v3 import judgments


def test_unknown_is_not_zero():
    row = dict(profile="p", code="m", grade="", evidence="test")

    def read(*rows):
        return judgments(pd.DataFrame(rows), {"p"}, {"m"})

    assert read(row) == {}
    zero = dict(row, grade="0")
    assert read(zero) == {("p", "m"): 0}
    for bad in [
        dict(row, grade="4"),
        dict(zero, evidence=""),
        dict(zero, code="unknown"),
    ]:
        with pytest.raises(ValueError):
            read(bad)
    with pytest.raises(ValueError):
        read(zero, zero)


def test_relative_features_are_query_local():
    x = np.random.default_rng(42).random((2, 939, 14))
    x[1] = 0
    z = enrich(x)
    assert z.shape == (2, 939, len(NAMES))
    assert np.isfinite(z).all() and not z[1].any()
    np.testing.assert_allclose(z[:1], enrich(x[:1]))
    np.testing.assert_allclose(z[:, ::-1], enrich(x[:, ::-1]))
    with pytest.raises(ValueError):
        enrich(x[:, :100])


def test_v3_fallback(monkeypatch):
    import ml.recommend as service
    from types import SimpleNamespace

    def loader(engine, artifact="reranker.joblib"):
        if artifact == "v3.joblib":
            raise FileNotFoundError
        return "v2"

    monkeypatch.setattr(service, "Recommender", loader)
    monkeypatch.setenv("SKILLGRAPH_RANKING", "v3")
    engine = SimpleNamespace()
    service.preload(engine)
    assert engine.recommender == "v2"
