use super::{gr4j, gr5j, gr6j};
use ndarray::{Array2, ArrayView2};
use rayon::prelude::{IntoParallelIterator, ParallelIterator};

/// Run independent daily series in parallel and return their final states and flows.
/// As with the scalar kernels, callers must supply compatible arrays and valid inputs.
pub fn run_parallel_models(
    model: &str,
    parameters: ArrayView2<'_, f64>,
    rainfall: ArrayView2<'_, f64>,
    evapotranspiration: ArrayView2<'_, f64>,
    states: ArrayView2<'_, f64>,
    uh1: ArrayView2<'_, f64>,
    uh2: ArrayView2<'_, f64>,
) -> (Array2<f64>, Array2<f64>, Array2<f64>, Array2<f64>) {
    let rainfall = rainfall.to_owned();
    let evapotranspiration = evapotranspiration.to_owned();
    let states = states.to_owned();
    let uh1 = uh1.to_owned();
    let uh2 = uh2.to_owned();

    // GR6J has the additional exponential store
    let nstates = match model {
        "gr4j" | "gr5j" => 2,
        "gr6j" => 3,
        _ => panic!("Expected gr4j, gr5j or gr6j"),
    };
    let (nseries, ndays) = rainfall.dim();

    let mut final_states = Array2::zeros((nseries, nstates));
    let mut final_uh1 = Array2::zeros(uh1.dim());
    let mut final_uh2 = Array2::zeros(uh2.dim());
    let mut flow = Array2::zeros((nseries, ndays));

    // Run each row independently in parallel; collect keeps the original row order.
    let results: Vec<_> = (0..nseries)
        .into_par_iter()
        .map(|index| {
            let parameters = parameters.row(index).to_vec();
            let rainfall = rainfall.row(index);
            let evapotranspiration = evapotranspiration.row(index);
            let states = states.row(index);
            let uh1 = uh1.row(index);
            let uh2 = uh2.row(index);

            match model {
                "gr4j" => gr4j::gr4j(&parameters, rainfall, evapotranspiration, states, uh1, uh2),
                "gr5j" => {
                    // GR5J has no UH1; preserve it to keep the same output layout for all models.
                    let (states, uh2, flow) =
                        gr5j::gr5j(&parameters, rainfall, evapotranspiration, states, uh2);
                    (states, uh1.to_owned(), uh2, flow)
                }
                "gr6j" => gr6j::gr6j(&parameters, rainfall, evapotranspiration, states, uh1, uh2),
                _ => unreachable!("Model name was validated before parallel execution"),
            }
        })
        .collect();

    // Copy each series result into the corresponding row of the output arrays.
    for (index, result) in results.into_iter().enumerate() {
        let (states, uh1, uh2, series_flow) = result;

        final_states.row_mut(index).assign(&states);
        final_uh1.row_mut(index).assign(&uh1);
        final_uh2.row_mut(index).assign(&uh2);
        flow.row_mut(index).assign(&series_flow);
    }

    (final_states, final_uh1, final_uh2, flow)
}

#[cfg(test)]
mod tests {
    use super::*;
    use ndarray::array;

    #[test]
    fn test_run_parallel_models() {
        // We testfor each model if the batch function produces same results as individual model runs
        for model in ["gr4j", "gr5j", "gr6j"] {
            // Use two different parameter sets to detect swapped or repeated rows.
            let parameters = match model {
                "gr4j" => array![
                    [257.238, 1.012, 88.235, 2.208],
                    [307.238, 1.012, 88.235, 2.208],
                ],
                "gr5j" => array![
                    [257.238, 1.012, 88.235, 2.208, 0.1],
                    [307.238, 1.012, 88.235, 2.208, 0.1],
                ],
                "gr6j" => array![
                    [257.238, 1.012, 88.235, 2.208, 0.1, 4.5],
                    [307.238, 1.012, 88.235, 2.208, 0.1, 4.5],
                ],
                _ => unreachable!("Test only covers GR4J, GR5J and GR6J"),
            };

            let states = match model {
                "gr6j" => array![[77.1714, 44.1175, -1.35], [60., 30., 0.8]],
                _ => array![[77.1714, 44.1175], [60., 30.]],
            };

            let uh1_width = match model {
                "gr5j" => 0,
                _ => 20,
            };
            let uh1 = Array2::from_elem((2, uh1_width), 0.1);
            let uh2 = Array2::from_elem((2, 40), 0.2);
            let rainfall = array![
                [0., 5., 12., 0., 1., 8., 3., 0.],
                [4., 0., 2., 10., 0., 6., 1., 7.],
            ];
            let evapotranspiration = Array2::from_elem((2, 8), 2.);

            // Run the batch simulation
            let (final_states, final_uh1, final_uh2, flow) = run_parallel_models(
                model,
                parameters.view(),
                rainfall.view(),
                evapotranspiration.view(),
                states.view(),
                uh1.view(),
                uh2.view(),
            );

            // Run the reference calculation for each row and compare with the batch results
            for index in 0..parameters.nrows() {
                let parameters = parameters.row(index).to_vec();
                let rainfall = rainfall.row(index);
                let evapotranspiration = evapotranspiration.row(index);
                let states = states.row(index);
                let uh1 = uh1.row(index);
                let uh2 = uh2.row(index);

                let (expected_states, expected_uh1, expected_uh2, expected_flow) = match model {
                    "gr4j" => {
                        gr4j::gr4j(&parameters, rainfall, evapotranspiration, states, uh1, uh2)
                    }
                    "gr5j" => {
                        let (states, uh2, flow) =
                            gr5j::gr5j(&parameters, rainfall, evapotranspiration, states, uh2);
                        (states, uh1.to_owned(), uh2, flow)
                    }
                    "gr6j" => {
                        gr6j::gr6j(&parameters, rainfall, evapotranspiration, states, uh1, uh2)
                    }
                    _ => unreachable!("Test only covers GR4J, GR5J and GR6J"),
                };

                assert_eq!(
                    final_states.row(index),
                    expected_states,
                    "{model}, row {index}: stores"
                );
                assert_eq!(
                    final_uh1.row(index),
                    expected_uh1,
                    "{model}, row {index}: UH1"
                );
                assert_eq!(
                    final_uh2.row(index),
                    expected_uh2,
                    "{model}, row {index}: UH2"
                );
                assert_eq!(flow.row(index), expected_flow, "{model}, row {index}: flow");
            }
        }
    }
}
