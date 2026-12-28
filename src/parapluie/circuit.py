"""Register-based helpers for building Stim circuits."""

import itertools
from typing import  Iterable, Literal

import stim


class Qubit:
    """A single qubit in a named register.

    Args:
        register: Register containing the qubit.
        index: Zero-based qubit index within the register.
    """

    def __init__(self, register: 'Register', index: int):
        self.register = register
        self.index = index

    def __repr__(self):
        return f"Qubit(\"{self.register.name}\", {self.index})"


class QubitSlice:
    """An ordered collection of qubits.

    Args:
        qubits: Qubits contained in the slice.
    """

    def __init__(self, qubits: list[Qubit]):
        self.qubits = qubits

    def __add__(self, slice: 'QubitSlice | Register') -> 'QubitSlice':
        """Return the concatenation of this slice and another slice or register."""
        if isinstance(slice, Register):
            slice = slice[:]
        return QubitSlice(self.qubits + slice.qubits)

    def __lshift__(self, shift: int) -> 'QubitSlice':
        """Rotate the slice left by ``shift`` positions."""
        return QubitSlice(self.qubits[shift:] + self.qubits[:shift])

    def __rshift__(self, shift: int) -> 'QubitSlice':
        """Rotate the slice right by ``shift`` positions."""
        return self.__lshift__(len(self) - shift)

    def __getitem__(self, qubits: int | Iterable[int] | slice) -> 'QubitSlice':
        """Select one or more qubits, checking that indices are in bounds."""
        if isinstance(qubits, slice):
            qubits = range(*qubits.indices(len(self)))
        elif isinstance(qubits, int):
            qubits = [qubits]
        for q in qubits:
            assert 0 <= q < len(
                self), f"Tried to access out-of-bounds qubit {q} of qubit slice ({len(self)} qubits)"
        return QubitSlice([self.qubits[i] for i in qubits])

    def __len__(self):
        return len(self.qubits)

    def __repr__(self):
        return f"QubitSlice[{', '.join([q.register.name + str(q.index) for q in self.qubits])}]"


class Register:
    """A named, fixed-size collection of qubits.

    Args:
        size: Number of qubits in the register.
        name: Unique register name within a circuit.
    """

    def __init__(self, size: int, name: str):
        self.size = size
        self.name = name

    def __getitem__(self, qubits: int | Iterable[int] | slice) -> QubitSlice:
        """Select qubits by index, iterable, or slice."""
        if isinstance(qubits, slice):
            qubits = range(*qubits.indices(len(self)))
        elif isinstance(qubits, int):
            qubits = [qubits]
        for q in qubits:
            assert 0 <= q < len(
                self), f"Tried to access out-of-bounds qubit {q} of register {self.name} ({len(self)} qubits)"
        return QubitSlice([Qubit(self, qubit) for qubit in qubits])

    def __add__(self, slice: 'QubitSlice | Register') -> QubitSlice:
        """Return the concatenation of this register and another register or slice."""
        if isinstance(slice, Register):
            slice = slice[:]
        return self[:] + slice

    def __len__(self):
        """Return the number of qubits in the register."""
        return self.size


class Record:
    """Measurement result IDs.

    Args:
        ids: Measurement IDs, in record order.
    """

    def __init__(self, ids: list[int]):
        self.ids = ids

    def __len__(self):
        """Return the number of measurement results in the record."""
        return len(self.ids)

    def __getitem__(self, indices: int | Iterable[int] | slice) -> 'Record':
        """Select measurement IDs by index, iterable, or slice."""
        if isinstance(indices, slice):
            indices = range(*indices.indices(len(self)))
        elif isinstance(indices, int):
            indices = [indices]
        for q in indices:
            assert 0 <= q < len(
                self), f"Tried to access out-of-bounds bit {q} of record of size {len(self.ids)} bit"
        return Record([self.ids[i] for i in indices])

    def __add__(self, slice: 'Record') -> 'Record':
        """Return the concatenation of two records."""
        return Record(self.ids + slice.ids)

    def __str__(self):
        return f"Record({self.ids})"


class RCircuit:
    """Build a Stim circuit from named qubit registers.
    Access the underlying stim circuit with `circuit.to_stim()`

    Args:
        *registers: Registers used by the circuit. Names must be unique.
    """

    def __init__(self, *registers: Register):
        assert len(registers) == len(
            set([register.name for register in registers])), "All register names must be unique"
        self.registers = {register.name: register for register in registers}
        self.indices: dict[str, int] = {}
        num_qubits = 0
        for register in registers:
            self.indices[register.name] = num_qubits
            num_qubits += register.size
        self.records: list[Record] = []
        self.aod = QubitSlice([])
        self.circuit = stim.Circuit()

    def _resolve_qubits(self, qubits: Register | QubitSlice) -> list[int]:
        """Resolves a qubit to an internal qubit"""
        if isinstance(qubits, Register):
            qubits = qubits[:]

        indices: list[int] = []
        for qubit in qubits.qubits:
            register, index = qubit.register, qubit.index
            assert register.name in self.registers and self.registers[
                register.name] == register, f"The register {register.name} is not part of the circuit"
            indices.append(self.indices[register.name] + index)
        return indices

    def _resolve_record(self, record: Record) -> list[stim.GateTarget]:
        """Resolve measurement IDs to Stim ``rec[...]`` targets."""
        num_measurements = sum([len(record) for record in self.records])
        measurement_positions: dict[int, int] = {}
        position = 0
        for saved_record in self.records:
            for record_id in saved_record.ids:
                measurement_positions[record_id] = position
                position += 1

        try:
            return [
                stim.target_rec(measurement_positions[record_id] - num_measurements)
                for record_id in record.ids
            ]
        except KeyError as error:
            raise AssertionError("Record contains a measurement ID from outside this circuit") from error

    def append(
        self, 
        name: str, 
        qubits: Register | QubitSlice, 
        targets: None | Register | QubitSlice = None,
        arg: float | Iterable[float] | None = None,
        tag: str = ""
    ):
        """Append a Stim gate to the circuit.

        Args:
            name: Stim gate name.
            qubits: Control, target, or measured qubits.
            targets: Target qubits for a two-qubit gate.
        """
        gate_data = stim.GateData(name)
        assert gate_data.is_unitary or gate_data.is_noisy_gate or gate_data.is_reset, f"Unsupported stim gate \"{name}\". Please use `RCircuit.measure` to add measurements"
        qubit_indices = self._resolve_qubits(qubits)
        if stim.gate_data(name).is_two_qubit_gate:
            assert targets is not None, f"No targets given for two-qubit-gate {name}"
            target_indices = self._resolve_qubits(targets)
            self.circuit.append(name, list(itertools.chain.from_iterable(
                [*zip(qubit_indices, target_indices)])))
        else:
            self.circuit.append(name, qubit_indices, arg=arg, tag=tag)

    def wait(self, microseconds: float | None = None):
        """Insert a timed circuit tick.

        Args:
            microseconds: Duration represented by the tick.
        """
        tag = ""
        if microseconds != None:
            tag = f"{microseconds}us"
        self.circuit.append("TICK", [], tag=tag)

    def aod_pickup(self, qubits: Register | QubitSlice):
        """Mark qubits as picked up by the AOD. If the AOD already holds a set of qubits
        the new qubits are added to the selection
        """
        self.aod += qubits
        qubit_indices = self._resolve_qubits(self.aod)
        self.circuit.append("I", [], tag=f"AOD:({', '.join(map(str,qubit_indices))})")

    def aod_drop(self):
        """Mark all AOD-held qubits as dropped."""
        self.aod = QubitSlice([])
        self.circuit.append("I", [], tag=f"AOD:()")

    def reset(self, qubits: Register | QubitSlice, basis: Literal["X", "Y", "Z"] = "Z"):
        """Reset qubits in X, Y, or Z basis.

        Args:
            qubits: Qubits to reset.
            basis: Reset basis.
        """
        assert basis in ("X", "Z", "Y")
        self.append("R" + basis, qubits)

    def measure(self, qubits: Register | QubitSlice, basis: Literal["X", "Y", "Z"] = "Z", relabel: None | list[int] = None) -> Record:
        """Measure qubits and return their measurement record.

        Args:
            qubits: Qubits to measure.
            basis: Measurement basis.
            relabel: Optional permutation mapping local positions to record IDs.

        Returns:
            The IDs assigned to the measurements.
        """
        assert basis in ("X", "Z", "Y")
        first_id = sum([len(record) for record in self.records])
        measurement_records = list(range(0, len(qubits)))
        if relabel is not None:
            assert len(relabel) == len(measurement_records)
            assert sorted(relabel) == measurement_records
            measurement_records = [first_id + relabel[r] for r in measurement_records]
        else:
            measurement_records = [first_id + r for r in measurement_records]

        self.append("M" + basis, qubits)
        record = Record(measurement_records)
        self.records.append(record)
        return record

    def add_detector(self, record: Record):
        """Add a detector for the measurement results in ``record``."""
        self.circuit.append("DETECTOR", self._resolve_record(record))

    def add_conditional_pauli(self, pauli: Literal["X", "Y", "Z"], control: Record, targets: Register | QubitSlice):
        """Apply a Pauli conditioned on matching measurement targets.

        Args:
            pauli: Pauli operation to apply.
            control: Measurement record providing control targets.
            targets: Qubits receiving the Pauli operation.
        """
        measurement_indices = self._resolve_record(control)
        qubit_indices = self._resolve_qubits(targets)
        self.circuit.append(
            "C" + pauli, list(itertools.chain.from_iterable([*zip(measurement_indices, qubit_indices)])))

    def add_observable(self, id: int, record: Record):
        """Include a measurement record in a Stim observable.

        Args:
            id: Observable index.
            record: Measurement results included in the observable.
        """
        self.circuit.append("OBSERVABLE_INCLUDE", self._resolve_record(record), arg=id)

    def to_stim(self) -> stim.Circuit:
        return self.circuit.copy()
    
