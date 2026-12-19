"""
@author: Mc-Zen
"""

import itertools
from typing import  Iterable, Literal

import stim


class Qubit:
    def __init__(self, register: 'Register', index: int):
        self.register = register
        self.index = index

    def __repr__(self):
        return f"Qubit(\"{self.register.name}\", {self.index})"


class QubitSlice:

    def __init__(self, qubits: list[Qubit]):
        self.qubits = qubits

    def __add__(self, slice: 'QubitSlice | Register') -> 'QubitSlice':
        if isinstance(slice, Register):
            slice = slice[:]
        return QubitSlice(self.qubits + slice.qubits)

    def __lshift__(self, shift: int) -> 'QubitSlice':
        return QubitSlice(self.qubits[shift:] + self.qubits[:shift])

    def __rshift__(self, shift: int) -> 'QubitSlice':
        return self.__lshift__(len(self) - shift)

    def __getitem__(self, qubits: int | Iterable[int] | slice) -> 'QubitSlice':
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
    def __init__(self, size: int, name: str):
        self.size = size
        self.name = name

    def __getitem__(self, qubits: int | Iterable[int] | slice) -> QubitSlice:
        if isinstance(qubits, slice):
            qubits = range(*qubits.indices(len(self)))
        elif isinstance(qubits, int):
            qubits = [qubits]
        for q in qubits:
            assert 0 <= q < len(
                self), f"Tried to access out-of-bounds qubit {q} of register {self.name} ({len(self)} qubits)"
        return QubitSlice([Qubit(self, qubit) for qubit in qubits])

    def __add__(self, slice: 'QubitSlice | Register') -> QubitSlice:
        if isinstance(slice, Register):
            slice = slice[:]
        return self[:] + slice

    def __len__(self):
        return self.size


class Record:
    def __init__(self, ids: list[int]):
        self.ids = ids

    def __len__(self):
        return len(self.ids)

    def __getitem__(self, indices: int | Iterable[int] | slice) -> 'Record':
        if isinstance(indices, slice):
            indices = range(*indices.indices(len(self)))
        elif isinstance(indices, int):
            indices = [indices]
        for q in indices:
            assert 0 <= q < len(
                self), f"Tried to access out-of-bounds bit {q} of record of size {len(self.ids)} bit"
        return Record([self.ids[i] for i in indices])

    def __add__(self, slice: 'Record') -> 'Record':
        return Record(self.ids + slice.ids)

    def __str__(self):
        return f"Record({self.ids})"


class RCircuit:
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

    def append(self, name: str, qubits: Register | QubitSlice, targets: None | Register | QubitSlice = None):
        qubit_indices = self._resolve_qubits(qubits)
        if stim.gate_data(name).is_two_qubit_gate:
            assert targets is not None, f"No targets given for two-qubit-gate {name}"
            target_indices = self._resolve_qubits(targets)
            self.circuit.append(name, list(itertools.chain.from_iterable(
                [*zip(qubit_indices, target_indices)])))
        else:
            self.circuit.append(name, qubit_indices)

    def wait(self, microseconds: float):
        self.circuit.append("TICK", [], tag=f"{microseconds}us")

    def aod_pickup(self, qubits: Register | QubitSlice):
        self.aod += qubits
        qubit_indices = self._resolve_qubits(self.aod)
        self.circuit.append("I", [], tag=f"AOD:({', '.join(map(str,qubit_indices))})")

    def aod_drop(self):
        self.aod = QubitSlice([])
        self.circuit.append("I", [], tag=f"AOD:()")

    def reset(self, qubits: Register | QubitSlice, basis: Literal["X", "Y", "Z"] = "Z"):
        assert basis in ("X", "Z", "Y")
        self.append("R" + basis, qubits)

    def measure(self, qubits: Register | QubitSlice, basis: Literal["X", "Y", "Z"] = "Z", relabel: None | list[int] = None) -> Record:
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
        self.circuit.append("DETECTOR", self._resolve_record(record))

    def add_conditional_pauli(self, pauli: Literal["X", "Y", "Z"], control: Record, targets: Register | QubitSlice):
        measurement_indices = self._resolve_record(control)
        qubit_indices = self._resolve_qubits(targets)
        self.circuit.append(
            "C" + pauli, list(itertools.chain.from_iterable([*zip(measurement_indices, qubit_indices)])))

    def add_observable(self, id: int, record: Record):
        self.circuit.append("OBSERVABLE_INCLUDE", self._resolve_record(record), arg=id)
