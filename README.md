
# Parapluie

<picture>
  <source media="(prefers-color-scheme: light)" srcset="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo.svg">
  <source media="(prefers-color-scheme: dark)" srcset="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo-dark.svg">
  <img alt="parapluie logo" src="https://github.com/Mc-Zen/parapluie/raw/main/docs/media/logo.svg">
</picture>

_Register-based helpers for building and augmenting [Stim](https://github.com/quantumlib/Stim) quantum circuits._

<!-- [![PyPI Package](https://img.shields.io/pypi/v/parapluie)](https://pypi.org/project/parapluie/) -->
[![MIT License](https://img.shields.io/badge/license-MIT-blue)](https://github.com/Mc-Zen/parapluie/blob/main/LICENSE)
[![Tests](https://github.com/Mc-Zen/parapluie/actions/workflows/run-tests.yml/badge.svg)](https://github.com/Mc-Zen/parapluie/actions/workflows/run-tests.yml)

Registers facilitate creating and handling large circuits. Gates can be applied to/between entire registers and slices of registers. Measuring a set of qubits returns a `Record` that internally deals with tracking the record indices which makes building detectors and observables much easier.

Parapluie provides:

- `RCircuit`, for building Stim circuits with named qubit registers.
- `Register`, `QubitSlice`, and `Record`, for slicing registers and tracking measurements.
- `NoiseModel`, for adding reset, gate, and idle noise to a Stim circuit.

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
R 0 1
H 0 1
CX 0 2
```

Registers are mapped to Stim qubit indices in registration order. Regular gates can be applied with `.append()` just as with `stim.Circuit`, only that 
- single-qubit operations take a register or qubit slice instead of a list of integers
- and two-qubit operations take to registers or qubit slices instead of an interleaved list of integers.
Measurements are instructed with `.measure()`, see below.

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

This example adds `CX 0 1 2 3`.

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


One way to specify a noise channel is to pass Stim noise instructions as `(name, argument)` tuples:

```python
from parapluie import NoiseModel

noise_model = NoiseModel(
    init=("X_ERROR", 0.01),
    single_qubit=("DEPOLARIZE1", 0.001),
    two_qubit=("DEPOLARIZE2", 0.002),
)

circuit = stim.Circuit("""
R 0 1
H 0 1
CZ 0 1 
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
```

The available noise fields are:

| Field | Applied after |
| --- | --- |
| `init` | Reset instructions |
| `single_qubit` | Single-qubit gates |
| `two_qubit` | Two-qubit gates |
| `idle` | Idle SLM qubits after a timed `TICK` |
| `idle_aod` | Idle AOD qubits after a timed `TICK`; defaults to `idle` |

Existing noisy Stim instructions are left unchanged.

### Timed idle noise and custom noise functions

Use `RCircuit.wait()` to add a timed tick. AOD qubits can be marked with
`aod_pickup()` and `aod_drop()` so idle noise is split into SLM and AOD groups.

```python
data = Register(4, "data")
circuit = RCircuit(data)
circuit.aod_pickup(data[[0, 1]])
circuit.wait(10)  # 10 microseconds
circuit.aod_drop()
circuit.wait(5)   # 5 microseconds

model = NoiseModel(
    idle=("DEPOLARIZE1", 0.0001),
    idle_aod=("DEPOLARIZE1", 0.0002),
)

noisy_circuit = model.apply(circuit.to_stim())
```

Callable noise can use the tick duration, measured in seconds:

```python
import stim
from parapluie import GateInfo


def time_dependent_idle(circuit: stim.Circuit,
                        gate_info: GateInfo) -> None:
    probability = 0.01 * gate_info.time
    circuit.append("DEPOLARIZE1", gate_info.targets, probability)


model = NoiseModel(idle=time_dependent_idle)
noisy_circuit = model.apply(circuit.to_stim())
```

A callable receives the output circuit and a `GateInfo` object. `GateInfo`
contains the instruction name in `name`, its Stim targets in `targets`, and the
timed tick duration in seconds in `time`. The `time` field is `0.0` for
non-tick instructions.

---

## License

This library is distributed under the MIT License.


