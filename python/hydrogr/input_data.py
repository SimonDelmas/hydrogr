import warnings
from datetime import datetime
from typing import List


import pandas as pd
import pandas.api.types as ptypes
from numpy import ndarray, stack


"""
Todo:
    - Add method to create train and test set from input data (not necessary in the handler)
    - Add method to get period based on the flow or the rainfall (not necessary in the handler) => Useful for specific calibration
"""


class InputDataHandler(object):
    """
    This class is an helper to ensure that the data used fit the model requirement
    in term (at least) of input time series and frequency.
    It also provide methods to manipulate the data (mainly apply function to it)
    and extract subset of data based on certain criterion (sub-period, flooding or low flow for example).

    Args:
        Model (ModelGrInterface): Model that will use the input data.
        data (Dataframe): Input data.

    Methods:
        get_sub_period(start_date, end_date) : Get input data on a sub-period.

    Example:

        >>> from hydrogr.input_data import InputDataHandler
        >>> from hydrogr.model_gr1a import ModelGr1a
        >>> input_handler = InputDataHandler(ModelGr1a, df)
    """

    def __init__(self, Model, data: pd.DataFrame):
        if not isinstance(data, pd.DataFrame):
            raise TypeError(
                "Expecting a pandas.Dataframe for input data, received {} instead.".format(
                    type(data)
                )
            )

        self.Model = Model

        self.data: pd.DataFrame = data
        self.__check_data()
        self.__check_data_frequency()

        self.n_inputs = len(self.data.index)
        self.start_date = self.data.index[0]
        self.end_date = self.data.index[-1]

    def get_sub_period(
        self, start_date: datetime, end_date: datetime
    ) -> "InputDataHandler":
        """Return a new input handler with input data on the selected period.

        Args:
            start_date (datetime): Period start date
            end_date (datetime): Period start date

        Returns:
            InputDataHandler: Data on the selected period.
        """
        if start_date < self.start_date:
            warnings.warn(
                "The selected start date ({}) is prior to the date of the first datasample : {}".format(
                    start_date, self.start_date
                )
            )
        if end_date > self.end_date:
            warnings.warn(
                "The selected end date ({}) is posterior to the date of the last datasample : {}".format(
                    end_date, self.end_date
                )
            )

        mask = (self.data.index >= start_date) & (self.data.index <= end_date)
        return InputDataHandler(self.Model, self.data.loc[mask])

    def __check_data(self):
        """
        Check input data type and frequency. Also checks the data prerequisites, defined in the models.
        """
        if not (
            isinstance(self.data.index, pd.DatetimeIndex)
            or isinstance(self.data.index, pd.PeriodIndex)
        ):
            raise TypeError(
                "Input data index should be datetime or period object. Received : {} instead.".format(
                    self.data.index.dtypes
                )
            )

        if isinstance(self.data.index, pd.PeriodIndex):
            self.data.index = self.data.index.to_timestamp()

        for prerequisite in self.Model.input_requirements:
            if prerequisite.name not in self.data:
                raise ValueError(
                    'Input data should contains "{}" data! Keyword "{}" not found.'.format(
                        prerequisite.name, prerequisite.name
                    )
                )
            elif not ptypes.is_float_dtype(self.data[prerequisite.name]):
                raise ValueError(
                    'Input data "{}" should be float! Currently : {}'.format(
                        prerequisite.name, self.data[prerequisite].dtypes
                    )
                )
            self.__check_for_na_in_inputs(prerequisite.name)

            if prerequisite.positive:
                self.__check_for_negative_values_in_inputs(prerequisite.name)

    def __check_data_frequency(self):
        """
        Check input data frequency using pandas offset aliases :
        https://pandas.pydata.org/pandas-docs/stable/user_guide/timeseries.html
        """
        freq = self.data.index.freq
        if freq is not None:
            freq = freq.name
        else:
            freq = pd.infer_freq(self.data.index)

        # For annual frequency pandas also return the month so we have to split the result :
        if freq.split("-")[0] in self.Model.frequency:
            return 0
        else:
            raise ValueError(
                "Incompatibility between the frequency of the data and the chosen model! \n "
                "Data frequency : {} \n "
                "Expected frequency for {} : {}".format(
                    freq, self.Model.name, self.Model.frequency
                )
            )

    def __check_for_na_in_inputs(self, column_name):
        detected_na = self.data[column_name].isnull().values.any()
        if detected_na:
            warnings.warn(f"NA detected in {column_name} series!")

    def __check_for_negative_values_in_inputs(self, column_name):
        detected_neg = (self.data[column_name] < 0.0).any()
        if detected_neg:
            warnings.warn(f"Negative values detected in {column_name} series!")


class BatchStates(object):
    """Store simulated flows and final states from a parallel GR simulation.

    Attributes:
        flow (ndarray): Simulated flow [mm/d], shaped (series, days).
        production_store (ndarray): Final production-store levels [mm],
            shaped (series,).
        routing_store (ndarray): Final routing-store levels [mm],
            shaped (series,).
        exponential_store (ndarray or None): Final GR6J exponential-store
            levels [mm], shaped (series,), or None for GR4J and GR5J.
        uh1 (ndarray): Final UH1 routing states, one row per series.
            Has shape (series, 0) for GR5J.
        uh2 (ndarray): Final UH2 routing states, one row per series.
        model (str): Model name: "gr4j", "gr5j", or "gr6j".
        parameters (ndarray): Parameters used for the run, shaped
            (series, number of parameters).

    Note:
        Pass this object as ``states`` to ParallelGrModels.run to continue
        with the same model family, parameters, and series order. Inputs must
        start immediately after the previous run's last timestep.
        States describe the end of the run, not each date in flow. Reservoir
        levels are stored in mm, not as filling fractions.
    """

    def __init__(
        self,
        flow: ndarray,
        production_store: ndarray,
        routing_store: ndarray,
        exponential_store: ndarray | None,
        uh1: ndarray,
        uh2: ndarray,
        model: str,
        parameters: ndarray,
    ):
        self.flow = flow
        self.production_store = production_store
        self.routing_store = routing_store
        self.exponential_store = exponential_store
        self.uh1 = uh1
        self.uh2 = uh2
        self.model = model
        self.parameters = parameters


class ParallelInputDataHandler(object):
    """Validate daily input datasets and prepare arrays for parallel GR models.

    Args:
        Model (type): Model class: ModelGr4j, ModelGr5j, or ModelGr6j.
        datasets (list[pd.DataFrame]): Non-empty list of input dataframes with
            identical date indexes, one per simulation. Each must contain
            floating-point precipitation and evapotranspiration in mm/day.
        states (BatchStates, optional): Initial states for a continuation.
            Must belong to the selected model family and use the same series
            order as the datasets. Defaults to None.

    Attributes:
        model (type): Selected model class.
        inputs (list[InputDataHandler]): Validated per-series input handlers.
        dates (pd.DatetimeIndex): Shared date index.
        precipitation (ndarray): Rainfall in mm/day, shaped (series, days).
        evapotranspiration (ndarray): Evapotranspiration in mm/day, with the
            same shape as precipitation.
        states (BatchStates or None): Optional continuation states.

    Raises:
        TypeError: If a dataset is not a dataframe or has an unsupported index.
        ValueError: If the model family, required columns, input dtypes,
            frequency, date alignment, or continuation model type is invalid.

    Note:
        Missing or negative weather values produce warnings. This handler
        prepares inputs but does not run simulations or reindex datasets.
        Dataset order must match the parameter order in ParallelGrModels.

    Example:
        >>> import pandas as pd
        >>> from hydrogr.gr4j import ModelGr4j
        >>> dates = pd.date_range("2008-12-29", periods=6, freq="D")
        >>> data = pd.DataFrame(
        ...     {"precipitation": [0., 5., 12., 0., 1., 8.],
        ...      "evapotranspiration": [2.] * 6},
        ...     index=dates,
        ... )
        >>> datasets = ParallelInputDataHandler(ModelGr4j, [data, data.copy()])
        >>> datasets.precipitation.shape
        (2, 6)
        >>> before = datasets.get_sub_period(dates[0], dates[2])
        >>> after = datasets.get_sub_period(dates[3], dates[-1])
        >>> before.precipitation.shape, after.precipitation.shape
        ((2, 3), (2, 3))
    """

    def __init__(
        self,
        Model,
        datasets: List[pd.DataFrame],
        states: BatchStates = None,
    ):
        self.model = Model

        model_name = Model.name
        if model_name not in ("gr4j", "gr5j", "gr6j"):
            raise ValueError(
                "All models in a group must have the same GR type among gr4j, gr5j, or gr6j"
            )

        self.inputs = [InputDataHandler(Model, dataset) for dataset in datasets]
        self.dates = self.inputs[0].data.index
        if any(not inputs.data.index.equals(self.dates) for inputs in self.inputs[1:]):
            raise ValueError("All input datasets must have the same dates")

        self.precipitation = stack(
            [
                inputs.data["precipitation"].to_numpy(dtype=float)
                for inputs in self.inputs
            ]
        )
        self.evapotranspiration = stack(
            [
                inputs.data["evapotranspiration"].to_numpy(dtype=float)
                for inputs in self.inputs
            ]
        )
        if states is not None and states.model != model_name:
            raise ValueError("Continuation requires the same model type")
        self.states = states

    def get_sub_period(
        self, start_date: datetime, end_date: datetime
    ) -> "ParallelInputDataHandler":
        """Select an inclusive date range for every series.

        Args:
            start_date (datetime): First date to include.
            end_date (datetime): Last date to include.

        Returns:
            ParallelInputDataHandler: New handler with the selected inputs and
            the same model class and continuation states as this handler.
        """

        inputs = [
            input_data.get_sub_period(start_date, end_date)
            for input_data in self.inputs
        ]
        return ParallelInputDataHandler(
            self.model, [input_data.data for input_data in inputs], states=self.states
        )


class InputRequirements(object):
    """
    Simple helper to define model mandatory input time series as well as the associated rules
    """

    def __init__(self, name, positive=False):
        self.name = name
        self.positive = positive
