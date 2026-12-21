from typing import Dict

import numpy as np

from hydrogr._hydrogr import run_parallel_models
from hydrogr.gr4j import ModelGr4j
from hydrogr.gr5j import ModelGr5j
from hydrogr.gr6j import ModelGr6j
from hydrogr.input_data import BatchStates
from hydrogr.model_interface import ParallelModelGrInterface


class ParallelGrModels(ParallelModelGrInterface):
    """Run independent daily GR4J, GR5J, or GR6J simulations in parallel.

    Each row represents one model simulation. Models may have different
    parameters, but must all be of the same type (GR4J, GR5J or GR6J).

    Args:
        Model (type): Model class: ModelGr4j, ModelGr5j, or ModelGr6j.
        parameters (list[dict[str, float]]): Non-empty list of parameter sets,
            one per simulation, in the same order as the input datasets.

    Attributes:
        models (list): Model instances created from the parameter sets.
        name (str): Shared model name: "gr4j", "gr5j", or "gr6j".
        n_models (int): Number of independent simulations.
        parameter_names (list[str]): Parameter order used by the numerical kernel.

    Note:
        Use run with a list of dataframes or a ParallelInputDataHandler.
        It returns a BatchStates object, with flow shaped (series, days).
        Missing or negative weather inputs produce warnings during validation.
        A run without supplied or handler states uses the models' initial
        states; final states are returned rather than stored in those models.
        For continuation, pass the previous result to run, preserve the model
        family, parameters, and series order, and do not overlap input dates.

    Examples:
        Simulate two stations with different parameters and compare a
        continuation after December 31, 2008 with the full-period run:

        >>> import numpy as np
        >>> import pandas as pd
        >>> from hydrogr.gr4j import ModelGr4j
        >>> from hydrogr.input_data import ParallelInputDataHandler
        >>> dates = pd.date_range("2008-12-29", periods=6, freq="D")
        >>> inputs = [
        ...     pd.DataFrame(
        ...         {"precipitation": rainfall, "evapotranspiration": [2.] * 6},
        ...         index=dates,
        ...     )
        ...     for rainfall in ([0., 5., 12., 0., 1., 8.],
        ...                      [4., 0., 2., 10., 0., 6.])
        ... ]
        >>> parameters = [
        ...     {"X1": 257.238, "X2": 1.012, "X3": 88.235, "X4": 2.208},
        ...     {"X1": 120.432, "X2": 1.561, "X3": 60.217, "X4": 3.014},
        ... ]
        >>> datasets = ParallelInputDataHandler(ModelGr4j, inputs)
        >>> models = ParallelGrModels(ModelGr4j, parameters)
        >>> outputs = models.run(datasets, None)
        >>> flow_df = pd.DataFrame(
        ...     outputs.flow.T, index=datasets.dates,
        ...     columns=["L0123001", "L0123002"],
        ... )
        >>> flow_df.shape
        (6, 2)
    """

    def __init__(
        self,
        Model: ModelGr4j | ModelGr5j | ModelGr6j,
        parameters: list[Dict[str, float]],
    ):
        """Instantiate the selected model family for each parameter set."""
        super().__init__(Model, parameters)
        self.name = Model.name
        self.n_models = len(self.models)
        self.parameter_names = list(self.models[0].parameters.keys())

    def _run_model(
        self,
        precipitation: np.ndarray,
        evapotranspiration: np.ndarray,
        states: BatchStates | None,
    ):
        """Call the parallel numerical kernel with aligned inputs and states.

        Args:
            precipitation (np.ndarray): Rainfall [mm/d], shaped (series, days).
            evapotranspiration (np.ndarray): Evapotranspiration [mm/d], with the
                same shape as ``precipitation``.
            states (BatchStates or None): Initial reservoir and unit hydrograph
                states in series order, or None to use the models' initial
                states. Reservoir levels must be expressed in mm.

        Returns:
            BatchStates: Simulated flows in mm/day and final states, together
            with the model name and parameters used for this run.

        Note:
            This internal method expects inputs and continuation states to be
            compatible with the model family and number of series. Use run for
            input validation and state selection. Parameters come from the
            current models, not from states.parameters.
        """
        precipitation = np.asarray(precipitation, dtype=float)
        evapotranspiration = np.asarray(evapotranspiration, dtype=float)

        parameters = np.array(
            [
                [model.parameters[name] for name in self.parameter_names]
                for model in self.models
            ],
            dtype=float,
        )

        if states is None:
            production_store, routing_store, exponential_store, uh1, uh2 = (
                self._set_states_zero()
            )
        else:
            production_store = states.production_store
            routing_store = states.routing_store
            exponential_store = states.exponential_store
            uh1 = states.uh1
            uh2 = states.uh2

        store_states = np.column_stack((production_store, routing_store))

        if self.name == "gr6j":
            store_states = np.column_stack((store_states, exponential_store))

        final_states, uh1, uh2, flow = run_parallel_models(
            self.name,
            parameters,
            precipitation,
            evapotranspiration,
            np.asarray(store_states, dtype=float),
            np.asarray(uh1, dtype=float),
            np.asarray(uh2, dtype=float),
        )

        production_store = final_states[:, 0]
        routing_store = final_states[:, 1]
        exponential_store = final_states[:, 2] if self.name == "gr6j" else None

        return BatchStates(
            flow=flow,
            production_store=production_store,
            routing_store=routing_store,
            exponential_store=exponential_store,
            uh1=uh1,
            uh2=uh2,
            model=self.name,
            parameters=parameters,
        )

    def _set_states_zero(self):
        """Build kernel state arrays from the models' current initial states.

        Despite its name, this method does not reset reservoir levels to zero.
        It converts model filling fractions to mm using X1 and X3, and X6 for
        the GR6J exponential store, and copies unit hydrograph states into
        rectangular arrays padded with zeros where necessary.

        Returns:
            tuple: Production and routing arrays shaped (series,), the GR6J
            exponential-store array shaped (series,) or None, and UH1 and UH2
            arrays with one row per series. UH1 has zero columns for GR5J.
        """
        production_store = np.zeros(self.n_models, dtype=float)
        routing_store = np.zeros(self.n_models, dtype=float)
        exponential_store = (
            np.zeros(self.n_models, dtype=float) if self.name == "gr6j" else None
        )

        if self.name == "gr5j":
            uh1_width = 0
        else:
            uh1_width = max(len(model.uh1) for model in self.models)
        uh2_width = max(len(model.uh2) for model in self.models)
        uh1 = np.zeros((self.n_models, uh1_width), dtype=float)
        uh2 = np.zeros((self.n_models, uh2_width), dtype=float)

        for index, model in enumerate(self.models):
            production_store[index] = model.production_store * model.parameters["X1"]
            routing_store[index] = model.routing_store * model.parameters["X3"]
            if self.name == "gr6j":
                exponential_store[index] = (
                    model.exponential_store * model.parameters["X6"]
                )

            if self.name != "gr5j":
                uh1[index, : len(model.uh1)] = model.uh1
            uh2[index, : len(model.uh2)] = model.uh2

        return production_store, routing_store, exponential_store, uh1, uh2
