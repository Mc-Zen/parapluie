"""Noise-model helpers for augmenting Stim circuits."""

from typing import Iterable, Callable
import numpy as np
import stim
import re


class GateInfo:
    def __init__(
        self,
        name: str,
        targets: list[stim.GateTarget],
        seconds: float = 0.,
        qubit_age: list[float] | None = None,
    ):
        self.name = name
        self.targets = targets
        self.seconds = seconds
        self.qubit_age = qubit_age.copy() if qubit_age is not None else None


Noise = None | tuple[str, float | Iterable[float]] | Callable[[
    stim.Circuit, GateInfo], None]
"""Noise specification: none, a named gate with arguments, or a callable."""
MNoise = None | float | Callable[[GateInfo], float]
"""Measurement noise specification: none, an error probability, or a callable."""


class NoiseModel:
    """Defines a circuit-level noise model for reset, idling, and gate noise.
    Through `noise_model.apply(Circuit)` the noise model can be applied to a 
    Stim circuit.

    - Tuple noise arguments uses a Stim gate name and probability or argument,
      iterable, e.g. `(DEPOLARIZE1, 0.12)`.
    - Gate and idle callbacks receive the output circuit and a :class:`GateInfo`.
      ```
      def my_noise(circuit: stim.Circuit, gate_info: GateInfo):
        if gate_info.name == "H":
          circuit.append("DEPOLARIZE1", gate_info.targets, 0.12)
      ```
      - `name` is the Stim operation name.
      - `targets` lists the Stim targets.
      - `seconds` is the tagged duration in seconds, or zero for untimed instructions.
      - `qubit_age` lists ages in seconds at instruction start by Stim qubit number.
        Ages restart when a reset or single-qubit measurement completes.
    - Measurement noise uses either a probability or a callable which returns
      a probability given a :class:`GateInfo`. Existing measurement noise in
      the circuit takes precedence and is not overwritten.


    Args:
        init: Noise applied after reset instructions (`R`, `RX`, `RY`, `RZ`).
        idle: Noise for inactive SLM qubits during timed instructions, including
            measurements. Supported units are `s`, `ms`, `us`, and `ns`.

        single_qubit: Noise applied after single-qubit gates.
        two_qubit: Noise applied after two-qubit gates.
        idle_aod: Similar to ``idle`` but applied to qubits in the AOD.
            Defaults to ``idle``.
        measurement: Probability of a readout bit flip.
    """

    def __init__(
        self,
        init: Noise = None,
        idle: Noise = None,
        single_qubit: Noise = None,
        two_qubit: Noise = None,
        idle_aod: Noise = None,
        measurement: MNoise = None
    ):
        self.init = init
        self.idle = idle
        self.measurement = measurement
        self.idle_aod = idle_aod if idle_aod is not None else idle
        self.single_qubit = single_qubit
        self.two_qubit = two_qubit

    def _apply_noise(
        self,
        circuit: stim.Circuit,
        noise: Noise,
        gate_info: GateInfo,
    ):
        """Append one noise specification to an output circuit."""
        if noise is None:
            return
        if not gate_info.targets:
            return
        if isinstance(noise, tuple):
            name, args = noise
            circuit.append(name, gate_info.targets, args)
        elif callable(noise):
            noise(circuit, gate_info)

    def apply(self, circuit: stim.Circuit) -> stim.Circuit:
        """Return a flattened copy of ``circuit`` with configured noise appended.

        Args:
            circuit: Source Stim circuit.

        Returns:
            A new Stim circuit containing the source instructions and noise.
        """
        circuit = circuit.flattened()
        result = stim.Circuit()
        num_qubits = circuit.num_qubits
        aod_qubits_by_tag: dict[str, list[stim.GateTarget]] = {}
        for instruction in circuit:
            if instruction.name != "I" or instruction.tag in aod_qubits_by_tag:
                continue
            match = re.match(r"AOD:\(([^)]*)\)", instruction.tag)
            if match is not None:
                tagged_qubits = [
                    stim.GateTarget(int(qubit.strip()))
                    for qubit in match.group(1).split(",")
                    if qubit.strip()
                ]
                aod_qubits_by_tag[instruction.tag] = tagged_qubits
                for qubit in tagged_qubits:
                    num_qubits = max(num_qubits, qubit.value + 1)

        self.qubit_ages = [0.0] * num_qubits  # in seconds
        aod_qubits: list[stim.GateTarget] = []
        for instruction in circuit:
            gate_data = stim.GateData(instruction.name)

            targets = instruction.targets_copy()
            if gate_data.name == "I" and "AOD" in instruction.tag:
                result.append(instruction)
                aod_qubits = aod_qubits_by_tag.get(instruction.tag, aod_qubits)
                continue

            seconds = 0
            if instruction.tag != "":
                match = re.match(r"^([0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?)([num]?)s$", instruction.tag)
                if match is not None:
                    value, prefix = match.groups()
                    value = float(value)
                    if prefix == "n":
                        value *= 1e-9
                    elif prefix == "u":
                        value *= 1e-6
                    elif prefix == "m":
                        value *= 1e-3
                    seconds = value

            gate_info = GateInfo(gate_data.name, targets, seconds, self.qubit_ages)
            is_measurement = instruction.num_measurements > 0 and gate_data.name in (
                "M", "MX", "MY", "MR", "MRX", "MRY", "MXX", "MYY", "MZZ", "MPP",
            )
            if is_measurement and self.measurement is not None and not instruction.gate_args_copy():
                probability = (
                    self.measurement(gate_info) if callable(self.measurement) else self.measurement
                )
                result.append(instruction.name, targets, probability, tag=instruction.tag)
            else:
                result.append(instruction)

            if gate_data.is_reset:
                if is_measurement:
                    gate_info = GateInfo(
                        gate_data.name.removeprefix("M"),
                        [stim.GateTarget(target.value) for target in targets],
                        seconds,
                        self.qubit_ages,
                    )
                self._apply_noise(result, self.init, gate_info)
            elif not gate_data.is_noisy_gate:
                if gate_data.is_single_qubit_gate:
                    self._apply_noise(result, self.single_qubit, gate_info)
                elif gate_data.is_two_qubit_gate:
                    self._apply_noise(result, self.two_qubit, gate_info)

            if seconds > 0:
                active_qubits = {target.qubit_value for target in targets}
                idle_qubits = [
                    stim.GateTarget(qubit)
                    for qubit in range(circuit.num_qubits)
                    if qubit not in active_qubits
                ]
                slm_qubits = [qubit for qubit in idle_qubits if qubit not in aod_qubits]
                self._apply_noise(
                    result,
                    self.idle,
                    GateInfo("TICK", slm_qubits, seconds, self.qubit_ages)
                )
                self._apply_noise(
                    result,
                    self.idle_aod,
                    GateInfo(
                        "TICK", [q for q in aod_qubits if q.value not in active_qubits],
                        seconds, self.qubit_ages
                    )
                )

            if seconds > 0:
                for qubit in range(len(self.qubit_ages)):
                    self.qubit_ages[qubit] += seconds
            if gate_data.is_reset or gate_data.name in ("M", "MX", "MY"):
                for target in targets:
                    if target.is_qubit_target:
                        self.qubit_ages[target.value] = 0.0
        return result

    @staticmethod
    def dephasing(strength: float):
        """Creates a dephasing channel with the given ``strength``."""
        def channel(circuit: stim.Circuit, gate_info: GateInfo):
            if strength > 0:
                circuit.append("Z_ERROR", gate_info.targets, strength)
        return channel

    @staticmethod
    def time_dephasing(T2: float):
        """Creates a time-dependent dephasing channel with a given ``T2`` 
        coherence time which translates to an error probability of
        $(1 - exp(-t/T2)) / 2$ where t is the duration.
        """
        def channel(circuit: stim.Circuit, gate_info: GateInfo):
            probability = (1 - np.exp(-gate_info.seconds/T2)) / 2
            if probability > 0:
                circuit.append("Z_ERROR", gate_info.targets, probability)
        return channel

    @staticmethod
    def depolarizing(strength: float):
        """Creates a depolarizing (one- or two-qubit, automatically reacting to the gate) 
        channel with the given ``strength``.
        """
        def channel(circuit: stim.Circuit, gate_info: GateInfo):
            if strength == 0:
                return
            gate_data = stim.GateData(gate_info.name)
            if gate_info.name == "TICK" or gate_data.is_single_qubit_gate:
                circuit.append("DEPOLARIZE1", gate_info.targets, strength)
            else:
                circuit.append("DEPOLARIZE2", gate_info.targets, strength)
        return channel

    @staticmethod
    def state_preparation(strength: float):
        """Creates a state preparation noise channel that applies Pauli-X noise
        to Z-basis resets and Pauli-Z noise to X-basis resets with the given ``strength``.
        """
        def channel(circuit: stim.Circuit, gate_info: GateInfo):
            if strength == 0:
                return
            assert gate_info.name in (
                "R", "RX", "RZ"), f"The noise channel `state_preparation` can only be applied to resets to X and Z basis, found {gate_info.name}."
            if gate_info.name == "RX":
                circuit.append("Z_ERROR", gate_info.targets, strength)
            else:
                circuit.append("X_ERROR", gate_info.targets, strength)
        return channel
