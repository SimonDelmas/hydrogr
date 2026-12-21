from pathlib import Path
import pytest
from pandas import read_pickle, read_csv


@pytest.fixture(scope="module")
def data_folder_path():
    main_path = Path(__file__).resolve().parent.parent.parent
    return main_path / "data"


@pytest.fixture(scope="module")
def dataset_l0123001(data_folder_path):
    df = read_pickle(data_folder_path / "L0123001.pkl")
    df.columns = [
        "date",
        "precipitation",
        "temperature",
        "evapotranspiration",
        "flow",
        "flow_mm",
    ]
    df.index = df["date"]
    return df


@pytest.fixture(scope="module")
def dataset_l0123003(data_folder_path):
    df = read_pickle(data_folder_path / "L0123003.pkl")
    df.columns = [
        "date",
        "precipitation",
        "temperature",
        "evapotranspiration",
        "flow",
        "flow_mm",
    ]
    df.index = df["date"]
    return df


@pytest.fixture(scope="module")
def dataset_l0123003(data_folder_path):
    df = read_pickle(data_folder_path / "L0123003.pkl")
    df.columns = [
        "date",
        "precipitation",
        "temperature",
        "evapotranspiration",
        "flow",
        "flow_mm",
    ]
    df.index = df["date"]
    return df


@pytest.fixture(scope="module")
def datasets_L0123001_2(data_folder_path):
    dfs = [
        read_csv(
            data_folder_path / f"{station}.csv",
            index_col="date",
            parse_dates=True,
            dayfirst=True,
        ).set_axis(
            ["precipitation", "temperature", "evapotranspiration", "flow", "flow_mm"],
            axis=1,
        )
        for station in ["L0123001", "L0123002"]
    ]
    return dfs


# data_folder_path = Path("/home/56168b/hydrogr_interne/hydrogr/data")
# datasets_L0123001_2 = [
#     read_csv(
#         data_folder_path / f"{station}.csv",
#         index_col="date",
#         parse_dates=True,
#         dayfirst=True,
#     ).set_axis(
#         ["precipitation", "temperature", "evapotranspiration", "flow", "flow_mm"],
#         axis=1,
#     )
#     for station in ["L0123001", "L0123002"]
# ]
