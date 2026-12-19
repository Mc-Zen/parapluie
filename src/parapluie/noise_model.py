"""Noise-model helpers for augmenting Stim circuits."""

from typing import Iterable, Callable
import stim
import re

class GateInfo:
    def __init__(self, name: str, targets: list[stim.GateTarget], seconds: float = 0.):
        self.name = name
        self.targets = targets
        self.seconds = seconds

Noise = None | tuple[str, float | Iterable[float]] | Callable[[
    stim.Circuit, GateInfo], None]
"""Noise specification: none, a named gate with arguments, or a callable."""




class NoiseModel:
    """Attach reset, idle, and gate noise to a Stim circuit.

    Tuple noise uses a Stim gate name and probability or argument iterable.
    Callable noise receives the output circuit and a :class:`GateInfo` containing
    the gate name, target list, and tick duration in seconds.

    Args:
        init: Noise applied after reset instructions.
        idle: Noise applied to idle SLM qubits.
        single_qubit: Noise applied after single-qubit gates.
        two_qubit: Noise applied after two-qubit gates.
        idle_aod: Noise applied to idle AOD qubits. Defaults to ``idle``.
    """

    def __init__(
        self,
        init: Noise = None,
        idle: Noise = None,
        single_qubit: Noise = None,
        two_qubit: Noise = None,
        idle_aod: Noise = None
    ):
        self.init = init
        self.idle = idle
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
        """Return a copy of ``circuit`` with configured noise appended.

        Args:
            circuit: Source Stim circuit.

        Returns:
            A new Stim circuit containing the source instructions and noise.
        """
        result = stim.Circuit()
        self.qubit_ages = [0] * circuit.num_qubits  # in microseconds
        aod_qubits: list[int] = []
        for instruction in circuit:
            result.append(instruction)

            gate_data = stim.GateData(instruction.name)
            if gate_data.is_noisy_gate:
                continue
            targets = instruction.targets_copy()
            if gate_data.name == "I" and "AOD" in instruction.tag:
                if instruction.tag == "AOD:()":
                    aod_qubits = []
                else:
                    match = re.match(r"AOD:\(([^)]*)\)", instruction.tag)
                    if match is not None:
                        contents = match.group(1)
                        aod_qubits = [
                            int(qubit.strip())
                            for qubit in contents.split(",")
                            if qubit.strip()
                        ]
                continue

            gate_info = GateInfo(gate_data.name, targets)

            if gate_data.is_reset:
                self._apply_noise(result, self.init, gate_info)
            elif gate_data.is_single_qubit_gate:
                self._apply_noise(result, self.single_qubit, gate_info)
            elif gate_data.is_two_qubit_gate:
                self._apply_noise(result, self.two_qubit, gate_info)
            elif gate_data.name == "TICK" and instruction.tag != "":
                match = re.match(r"^([0-9]*\.?[0-9]+)([num]?)s$", instruction.tag)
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
                    qubits = list(range(circuit.num_qubits))
                    slm_qubits = [stim.GateTarget(qubit)
                                  for qubit in qubits if qubit not in aod_qubits]
                    self._apply_noise(
                        result,
                        self.idle,
                        GateInfo("TICK", slm_qubits, seconds=seconds)
                    )
                    self._apply_noise(
                        result,
                        self.idle_aod,
                        GateInfo("TICK", [stim.GateTarget(q)
                                 for q in aod_qubits], seconds=seconds)
                    )
        return result
