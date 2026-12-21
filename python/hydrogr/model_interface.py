import abc
from typing import Any, Dict, List

from pandas import DataFrame
from numpy import ndarray

from hydrogr.input_data import (
    BatchStates,
    InputDataHandler,
    InputRequirements,
    ParallelInputDataHandler,
)


class ModelGrInterface(object, metaclass=abc.ABCMeta):
    """Interface for GR models. Also implement common methods, in particular the run() function.
    N.B : All GR model should possess class attribute listed in __mandatory_class_properties below!

    Args:
        parameters (Dict[str, float]): Model parameters.

    Methods:
        run(inputs):
            Run the model over the period of the input data.
        set_parameters(parameters):
            Set model parameters.
        set_states(states):
            Set model states.
        get_states():
            Get model states.

    """

    __mandatory_class_properties = [
        "name",
        "model",
        "frequency",
        "parameters_names",
        "states_names",
    ]
    input_requirements = [
        InputRequirements(name="precipitation", positive=True),
        InputRequirements(name="evapotranspiration", positive=True),
    ]

    def __init__(self, parameters: Dict[str, float]):
        """Constructs an ModelGrInterface object.

        Args:
            parameters (Dict[str, float]): Value of the parameters require by the model.
        """
        # Check that model posses all mandatory properties :
        for property_name in ModelGrInterface.__mandatory_class_properties:
            if not hasattr(self, property_name):
                raise AttributeError(
                    "All models have to possess the attribute : {}".format(
                        property_name
                    )
                )

        self.set_parameters(parameters)

    def run(self, inputs: DataFrame) -> DataFrame:
        """Run the model on the given input data. Return the results as a Pandas dataframe.

        Args:
            inputs (DataFrame): Dataframe that define the require inputs time series for the simulation duration.

        Returns:
            DataFrame: Dataframe that contains the results of the simulation, for each timestamp in the input data.
        """
        inputs = InputDataHandler(
            self, inputs
        )  # To ensure input data is coherent with the model.
        return self._run_model(inputs.data)

    @abc.abstractmethod
    def set_parameters(self, parameters: Dict[str, float]):
        """Set the model static parameters.

        Args:
            parameters (dict): Value of the parameters require by the model.
        """
        raise NotImplementedError("Not implemented in abstract class!")

    @abc.abstractmethod
    def set_states(self, states: Dict[str, Any]):
        """Set the model state.

        Args:
            states (Dict[str, Any]): Dictionary that contains the model state.
        """
        raise NotImplementedError("Not implemented in abstract class!")

    @abc.abstractmethod
    def get_states(self) -> Dict[str, Any]:
        """Get model states as dict.

        Returns:
            Dict[str, Any]: Dictionary that contains the model state.
        """
        raise NotImplementedError("Not implemented in abstract class!")

    @abc.abstractmethod
    def _run_model(self, inputs: DataFrame):
        raise NotImplementedError("Not implemented in abstract class!")


class ParallelModelGrInterface(object, metaclass=abc.ABCMeta):
    """Define the common input and continuation API for parallel GR models.

    Subclasses implement _run_model to calculate flows and final states.
    The public run method accepts either a list of per-series dataframes or a
    ParallelInputDataHandler and resolves the initial states for the run.
    """

    def __init__(self, Model: ModelGrInterface, parameters: List[Dict[str, float]]):
        """Create one model instance per parameter set.

        Args:
            Model (type): GR model class to instantiate for every series.
            parameters (list[dict[str, float]]): Non-empty list of parameter sets.
        """
        self.models = [Model(params) for params in parameters]
        self.Model = Model

    def run(
        self,
        datasets: List[DataFrame] | ParallelInputDataHandler,
        states: BatchStates | None = None,
    ) -> BatchStates:
        """Simulate each series and return its flows and final states.

        Args:
            datasets (list[DataFrame] | ParallelInputDataHandler): Daily inputs,
                one dataset per model, in parameter order. A list is validated
                and converted to a ParallelInputDataHandler.
            states (BatchStates, optional): Initial states for each model.
                When supplied, these take precedence over the handler's states.
                Otherwise, the handler's states are used, if present. If
                neither provides states, the models' initial states are used.

        Returns:
            BatchStates: Flows in mm/day, shaped (series, days), plus final
            reservoir and unit hydrograph states and the parameters used.

        Raises:
            ValueError: If continuation states belong to another model family.
                Input validation can also raise TypeError or ValueError.
        """
        if not isinstance(datasets, ParallelInputDataHandler):
            datasets = ParallelInputDataHandler(
                self.Model, datasets, states
            )  # To ensure input data is coherent with the models.
        if states is None:
            states = datasets.states
        if states is not None and states.model != self.Model.name:
            raise ValueError("Continuation requires the same model type")
        return self._run_model(
            datasets.precipitation,
            datasets.evapotranspiration,
            states,
        )

    @abc.abstractmethod
    def _run_model(
        self,
        precipitation: ndarray,
        evapotranspiration: ndarray,
        states: BatchStates = None,
    ):
        """Implement the numerical simulation for aligned per-series inputs.

        Args:
            precipitation (ndarray): Rainfall in mm/day, shaped (series, days).
            evapotranspiration (ndarray): Evapotranspiration in mm/day, with
                the same shape as precipitation.
            states (BatchStates, optional): Resolved initial states, or None
                to use the models' initial states.

        Returns:
            BatchStates: Simulated flows and final states for every series.
        """
        raise NotImplementedError("Not implemented in abstract class!")
