import datetime

import pytest
from hydrogr.gr4j import ModelGr4j
from hydrogr.input_data import InputDataHandler, ParallelInputDataHandler
from test.conftest import dataset_l0123001


def test_input_daily_data_datetime_index(dataset_l0123001):
    _ = InputDataHandler(ModelGr4j, dataset_l0123001)

    with pytest.warns(UserWarning) as record:
        dataset_l0123001.loc[dataset_l0123001.index[0], "precipitation"] = -1
        _ = InputDataHandler(ModelGr4j, dataset_l0123001)
        assert len(record) == 1
        assert "Negative values" in str(record[0].message)

    with pytest.warns(UserWarning) as record:
        dataset_l0123001.loc[dataset_l0123001.index[0], "precipitation"] = float("nan")
        _ = InputDataHandler(ModelGr4j, dataset_l0123001)
        assert len(record) == 1
        assert "NA detected" in str(record[0].message)


@pytest.mark.filterwarnings("ignore:The selected start date")
@pytest.mark.filterwarnings("ignore:The selected end date")
def test_input_data_get_sub_period(dataset_l0123001):
    input_data_handler = InputDataHandler(ModelGr4j, dataset_l0123001)
    main_start_date = datetime.datetime(1984, 1, 1, 0, 0, 0)
    main_end_date = datetime.datetime(2012, 12, 31, 0, 0, 0)
    assert input_data_handler.start_date == main_start_date
    assert input_data_handler.end_date == main_end_date

    start_date = datetime.datetime(1989, 1, 1, 0, 0)
    end_date = datetime.datetime(1999, 12, 31, 0, 0)
    sub_input = input_data_handler.get_sub_period(start_date, end_date)
    assert input_data_handler.start_date == main_start_date
    assert input_data_handler.end_date == main_end_date
    assert sub_input.start_date == start_date
    assert sub_input.end_date == end_date

    start_date = datetime.datetime(1970, 1, 1, 0, 0)
    end_date = datetime.datetime(2222, 12, 31, 0, 0)
    sub_input = input_data_handler.get_sub_period(start_date, end_date)
    assert input_data_handler.start_date == main_start_date
    assert input_data_handler.end_date == main_end_date
    assert sub_input.start_date == main_start_date
    assert sub_input.end_date == main_end_date


def test_parallel_input_data_handler(datasets_L0123001_2):
    handler_para = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)

    for index, data in enumerate(datasets_L0123001_2):
        handler = InputDataHandler(ModelGr4j, data)

        assert handler_para.dates.nunique() == handler.data.index.nunique()
        assert handler_para.inputs[index].data.shape == handler.data.shape


def test_parallel_input_daily_data_datetime_index(datasets_L0123001_2):
    _ = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)

    with pytest.warns(UserWarning) as record:
        datasets_L0123001_2[0].loc[
            datasets_L0123001_2[0].index[0], "precipitation"
        ] = -1
        _ = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)
        assert len(record) == 1
        assert "Negative values" in str(record[0].message)

    with pytest.warns(UserWarning) as record:
        datasets_L0123001_2[0].loc[datasets_L0123001_2[0].index[0], "precipitation"] = (
            float("nan")
        )
        _ = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)
        assert len(record) == 1
        assert "NA detected" in str(record[0].message)


def test_parallel_input_data_get_sub_period(datasets_L0123001_2):
    handler_para = ParallelInputDataHandler(ModelGr4j, datasets_L0123001_2)

    start_date = datetime.datetime(1989, 1, 1, 0, 0)
    end_date = datetime.datetime(1999, 12, 31, 0, 0)
    sub_handler_para = handler_para.get_sub_period(start_date, end_date)

    for index, data in enumerate(datasets_L0123001_2):
        handler = InputDataHandler(ModelGr4j, data)
        sub_handler = handler.get_sub_period(start_date, end_date)

        assert sub_handler_para.inputs[index].data.shape == sub_handler.data.shape
        assert sub_handler_para.dates.nunique() == sub_handler.data.index.nunique()
