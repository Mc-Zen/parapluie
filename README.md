
# Parapluie

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo-dark.svg">
  <img alt="parapluie logo" src="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo.svg">
</picture>

_Register-based wrapper for building and augmenting [Stim](https://github.com/quantumlib/Stim) quantum circuits._

<!-- [![PyPI Package](https://img.shields.io/pypi/v/parapluie)](https://pypi.org/project/parapluie/) -->
[![MIT License](https://img.shields.io/badge/license-MIT-blue)](https://github.com/Mc-Zen/parapluie/blob/main/LICENSE)
[![Tests](https://github.com/Mc-Zen/parapluie/actions/workflows/run-tests.yml/badge.svg)](https://github.com/Mc-Zen/parapluie/actions/workflows/run-tests.yml)

Registers facilitate creating and handling large circuits. Gates can be applied to/between entire registers and slices of registers. Measuring a set of qubits returns a `Record` that internally deals with tracking the record indices which makes building detectors and observables easier.

Parapluie provides:

- `RCircuit`, for building Stim circuits with named qubit registers.
- `Register`, `QubitSlice`, and `Record`, for slicing registers and tracking measurements.
- `NoiseModel`, for adding reset, gate, and idle noise according to a custom circuit-noise model to a Stim circuit.

## Installation

```bash
pip install parapluie
```


## Building a circuit with `RCircuit`

Create registers, group qubits with slices, and append Stim instructions with `RCircuit`:

```python
from parapluie import RCircuit, Register

data = Register(3, "data")
aux = Register(3, "aux")
circuit = RCircuit(data, aux)

circuit.reset(data + aux)
circuit.append("H", data)
circuit.append("CX", data, aux) # pairwise CX gates between data and aux

stim_circuit = circuit.to_stim()
print(stim_circuit)
```

Output:

```text
R 0 1 2 3 4 5
H 0 1 2
CX 0 3 1 4 2 5
```

Registers are mapped to Stim qubit indices in registration order. Regular gates can be applied with `.append()` just as with `stim.Circuit`, only that 
- single-qubit operations take a register or qubit slice instead of a list of integers
- and two-qubit operations take two registers or qubit slices instead of an interleaved list of integers.
- Measurements are instructed with `.measure()`, see below.

### Register slicing

Slicing returns a `QubitSlice`. Such a slice can be concatenated with other slices or  registers:

```python
q = Register(6, "q")
first_three = q[:3]
last_three = q[3:]
interleaved = q[[0, 2, 4]]
rotated = q[:] << 2  # rotate left
combined = first_three + last_three
```

For two-qubit gates, the control and target slices must contain matching qubit
counts:

```python
circuit = RCircuit(q)
circuit.append("CX", q[[0, 2]], q[[1, 3]])
```

This example adds `CX 0 1 2 3` to the circuit.

### Measurements and feedback

The method `.measure()` returns a `Record` that can be used by detectors, observables, and
classically controlled operations:

```python
q = Register(3, "q")
circuit = RCircuit(q)

record = circuit.measure(q, basis="Z")
circuit.add_detector(record[0, 2])
circuit.add_observable(0, record)

circuit.add_conditional_pauli("X", record[1], q[0])

print(circuit.to_stim())
```


## Adding noise with `NoiseModel`

Through `NoiseModel`, _parapluie_ provides a structured way to add circuit-level noise to a Stim circuit. You define a noise model by specifying noise channels for state preparation, idling, and gates and then apply it to circuit instances.

The available noise hooks are:

| Field | When it applies |
| --- | --- |
| `init` | After reset instructions |
| `single_qubit` | After single-qubit gates |
| `two_qubit` | After two-qubit gates |
| `idle` | Inactive SLM qubits during timed instructions, including measurements |
| `idle_aod` | Inactive AOD qubits during timed instructions, including measurements. Defaults to `idle`. |
| `measurement` | Readout bit flips |


One way to specify a noise channel is to pass noisy Stim  instructions as `(name, argument)` tuples:
In the case of measurement noise, a probability suffices.

```python
import stim
from parapluie import NoiseModel

noise_model = NoiseModel(
    init=("X_ERROR", 0.01),
    single_qubit=("DEPOLARIZE1", 0.001),
    two_qubit=("DEPOLARIZE2", 0.002),
    measurement=0.01
)

circuit = stim.Circuit("""
R 0 1
H 0 1
CZ 0 1 
M 1
""")

noisy_circuit = noise_model.apply(circuit)
print(noisy_circuit)
```

Output:

```text
R 0 1
X_ERROR(0.01) 0 1
H 0 1
DEPOLARIZE1(0.001) 0 1
CZ 0 1
DEPOLARIZE2(0.002) 0 1
M(0.01) 1
```


### Timed idle noise and custom noise functions

Use `RCircuit.wait()` to add a timed tick. AOD qubits can be marked with
`aod_pickup()` and `aod_drop()` so idle noise is split into SLM and AOD groups.

```python
data = Register(4, "data")
circuit = RCircuit(data)
circuit.aod_pickup(data[[0, 1]])
circuit.wait(10e-6)  # 10 microseconds
circuit.aod_drop()
circuit.wait(5e-6)   # 5 microseconds

model = NoiseModel(
    idle=("DEPOLARIZE1", 0.0001),
    idle_aod=("DEPOLARIZE1", 0.0002),
)

noisy_circuit = model.apply(circuit.to_stim())
```

Idle callbacks can use the instruction duration in seconds.

```python
import stim
import numpy as np
from parapluie import GateInfo

T2 = 20e-3

def dephasing(circuit: stim.Circuit, gate_info: GateInfo):
    probability = (1 - np.exp(-gate_info.seconds/T2)) / 2
    circuit.append("Z_Error", gate_info.targets, probability)


model = NoiseModel(idle=dephasing)
noisy_circuit = model.apply(circuit.to_stim())
```

Gate and idle callbacks receive the output circuit and a `GateInfo` with the
operation `name`, Stim `targets`, and duration in `seconds`. Untimed instructions
have zero duration. `qubit_age` lists each qubit's age in seconds at instruction
start, indexed by Stim qubit number. Ages start at zero and restart when a reset
or single-qubit measurement completes.

### Built-in noise presets

`NoiseModel` provides reusable callable noise channels:

| Preset | Description |
| --- | --- |
| `dephasing(strength)` | Appends `Z_ERROR` with a fixed probability. |
| `time_dephasing(T2)` | Appends `Z_ERROR` with probability `(1 - exp(-t/T2)) / 2`, where `t` is the instruction duration. |
| `depolarizing(strength)` | Appends one- or two-qubit depolarizing noise, based on the gate. |
| `state_preparation(strength)` | Appends preparation error noise after reset instructions: `X_ERROR` for Z-basis resets and `Z_ERROR` for X-basis resets. |

Presets can be assigned directly to any matching noise hook:

```python
model = NoiseModel(
    init=NoiseModel.state_preparation(0.001),
    idle=NoiseModel.time_dephasing(T2=20e-3),
    single_qubit=NoiseModel.depolarizing(0.0001),
    two_qubit=NoiseModel.depolarizing(0.001),
)
```

For fixed dephasing, use `NoiseModel.dephasing(0.01)`. For idle-only
depolarizing noise, the preset automatically uses `DEPOLARIZE1`.


## License

This library is distributed under the MIT License.
