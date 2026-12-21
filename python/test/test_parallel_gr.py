import datetime

import pytest

from hydrogr.gr4j import ModelGr4j
from hydrogr.gr6j import ModelGr6j
from hydrogr.input_data import ParallelInputDataHandler
from hydrogr.parallel_gr import ParallelGrModels


def test_parallel_gr(datasets_L0123001_2):
    parameters = [
        {"X1": 257.238, "X2": 1.012, "X3": 88.235, "X4": 2.208},
        {"X1": 120.432, "X2": 1.561, "X3": 60.217, "X4": 3.014},
    ]

    datasets = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)

    gr4j_models = ParallelGrModels(
        ModelGr4j,
        parameters,
    )
    outputs = gr4j_models.run(datasets, None)

    assert outputs.flow.shape == (2, datasets.dates.shape[0])

    for index, inputs in enumerate(datasets.inputs):
        reference = ModelGr4j(parameters[index].copy())
        expected = reference.run(inputs.data)

        assert (outputs.flow[index] == expected["flow"]).all()
        assert outputs.production_store[index] / parameters[index][
            "X1"
        ] == pytest.approx(reference.production_store)
        assert outputs.routing_store[index] / parameters[index]["X3"] == pytest.approx(
            reference.routing_store
        )
        assert outputs.exponential_store is None


def test_parallel_gr_continuation(datasets_L0123001_2):
    split_date = datetime.datetime(2008, 12, 31, 0, 0)
    parameters = [
        {"X1": 257.238, "X2": 1.012, "X3": 88.235, "X4": 2.208},
        {"X1": 120.432, "X2": 1.561, "X3": 60.217, "X4": 3.014},
    ]

    datasets = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)

    gr4j_models = ParallelGrModels(
        ModelGr4j,
        parameters,
    )
    all = gr4j_models.run(datasets, None)

    split = datasets.dates.searchsorted(split_date) + 1
    datasets_before = datasets.get_sub_period(datasets.dates[0], split_date)
    before = gr4j_models.run(datasets_before, None)

    assert (before.flow == all.flow[:, :split]).all()

    datasets_after = datasets.get_sub_period(datasets.dates[split], datasets.dates[-1])
    after = gr4j_models.run(datasets_after, before)

    assert (after.flow == all.flow[:, split:]).all()
    assert (after.production_store == all.production_store).all()
    assert (after.routing_store == all.routing_store).all()
    assert (after.uh1 == all.uh1).all()
    assert (after.uh2 == all.uh2).all()


def test_parallel_gr6j_expo_store(datasets_L0123001_2):
    parameters = [
        {"X1": 257.238, "X2": 1.012, "X3": 88.235, "X4": 2.208, "X5": 0.1, "X6": 4.5},
        {"X1": 120.432, "X2": 1.561, "X3": 60.217, "X4": 3.014, "X5": 0.5, "X6": 3.2},
    ]

    datasets = ParallelInputDataHandler(ModelGr6j, datasets_L0123001_2)

    gr6j_models = ParallelGrModels(
        ModelGr6j,
        parameters,
    )
    outputs = gr6j_models.run(datasets, None)

    assert outputs.flow.shape == (2, datasets.dates.shape[0])
    assert outputs.exponential_store.shape == (2,)

    for index, inputs in enumerate(datasets.inputs):
        reference = ModelGr6j(parameters[index].copy())
        expected = reference.run(inputs.data)

        assert (outputs.flow[index] == expected["flow"]).all()
