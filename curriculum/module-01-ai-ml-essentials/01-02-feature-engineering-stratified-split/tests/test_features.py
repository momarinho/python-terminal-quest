import pytest
from features import DatasetSplit, TabularEncoder, stratified_split


def _sample_records() -> list[dict[str, object]]:
    records: list[dict[str, object]] = []
    for i in range(20):
        records.append(
            {
                "id": f"c-{i}",
                "tenure": i + 1,
                "spend": 100.0 + i * 10.0,
                "plan": ["starter", "pro", "enterprise"][i % 3],
                "churn": 1 if i < 5 else 0,
            }
        )
    return records


def test_stratified_split_preserves_class_ratios_and_determinism() -> None:
    records = _sample_records()
    s1 = stratified_split(records, label_key="churn", val_ratio=0.2, test_ratio=0.2, seed=7)
    s2 = stratified_split(records, label_key="churn", val_ratio=0.2, test_ratio=0.2, seed=7)

    assert isinstance(s1, DatasetSplit)
    assert s1 == s2
    assert len(s1.train) + len(s1.val) + len(s1.test) == 20
    assert sum(1 for r in s1.test if r["churn"] == 1) == 1
    assert sum(1 for r in s1.val if r["churn"] == 1) == 1
    assert sum(1 for r in s1.train if r["churn"] == 1) == 3
    assert sum(1 for r in s1.test if r["churn"] == 0) == 3
    assert sum(1 for r in s1.val if r["churn"] == 0) == 3


def test_stratified_split_validation_errors() -> None:
    with pytest.raises(ValueError):
        stratified_split([], label_key="churn")
    with pytest.raises(ValueError):
        stratified_split(_sample_records(), label_key="churn", val_ratio=0.6, test_ratio=0.4)
    with pytest.raises(KeyError):
        stratified_split([{"tenure": 3}], label_key="churn")


def test_tabular_encoder_leak_free_fit_transform_and_unseen_categories() -> None:
    train = [
        {"tenure": 10.0, "spend": 100.0, "plan": "pro", "const": 5.0},
        {"tenure": 20.0, "spend": 200.0, "plan": "starter", "const": 5.0},
        {"tenure": None, "spend": 300.0, "plan": "pro", "const": 5.0},
    ]
    test = [
        {"tenure": 20.0, "spend": None, "plan": "enterprise", "const": 5.0},
        {"tenure": 10.0, "spend": 100.0, "plan": None, "const": 5.0},
    ]

    enc = TabularEncoder(
        numeric_keys=["tenure", "spend", "const"],
        categorical_keys=["plan"],
    )
    with pytest.raises(RuntimeError):
        enc.transform(test)
    with pytest.raises(RuntimeError):
        enc.feature_names()

    x_train = enc.fit_transform(train)
    assert enc.feature_names() == [
        "num:tenure",
        "num:spend",
        "num:const",
        "cat:plan=pro",
        "cat:plan=starter",
    ]
    # tenure mean=15, std=5 -> row0= -1.0, row1= +1.0, row2(None)= 0.0
    assert x_train[0][:3] == pytest.approx([-1.0, -1.22474487, 0.0], abs=1e-6)
    assert x_train[2][0] == pytest.approx(0.0)
    assert x_train[0][3:] == [1.0, 0.0]
    assert x_train[1][3:] == [0.0, 1.0]

    # Unseen category 'enterprise' and None must NOT leak into feature_names or crash
    x_test = enc.transform(test)
    assert enc.feature_names() == [
        "num:tenure",
        "num:spend",
        "num:const",
        "cat:plan=pro",
        "cat:plan=starter",
    ]
    assert x_test[0] == pytest.approx([1.0, 0.0, 0.0, 0.0, 0.0])
    assert x_test[1][3:] == [0.0, 0.0]


def test_tabular_encoder_rejects_empty_or_all_none_numeric() -> None:
    enc = TabularEncoder(numeric_keys=["a"], categorical_keys=[])
    with pytest.raises(ValueError):
        enc.fit([])
    with pytest.raises(ValueError):
        enc.fit([{"a": None}, {"a": None}])
