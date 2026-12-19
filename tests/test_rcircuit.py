import unittest

import stim

from src.circuitools.rcircuit import (
    Qubit,
    RCircuit,
    Record,
    Register,
)



class RCircuitTests(unittest.TestCase):
    def setUp(self):
        self.data = Register(2, "data")
        self.ancilla = Register(2, "anc")
        self.circuit = RCircuit(self.data, self.ancilla)

    def test_register_offsets_and_duplicate_names(self):
        self.assertEqual(self.circuit.indices, {"data": 0, "anc": 2})
        self.assertEqual(self.circuit._resolve_qubits(self.data), [0, 1])
        self.assertEqual(self.circuit._resolve_qubits(self.ancilla), [2, 3])
        with self.assertRaises(AssertionError):
            RCircuit(Register(1, "q"), Register(1, "q"))

    def test_foreign_register_is_rejected(self):
        foreign = Register(1, "foreign")
        with self.assertRaises(AssertionError):
            self.circuit._resolve_qubits(foreign)

    def test_append_single_qubit_gate(self):
        self.circuit.append("H", self.data)
        self.assertEqual(str(self.circuit.circuit), "H 0 1")

    def test_append_two_qubit_gate_pairs_controls_and_targets(self):
        controls = Register(2, "control")
        targets = Register(2, "target")
        circuit = RCircuit(controls, targets)
        circuit.append("CX", controls, targets)
        self.assertEqual(str(circuit.circuit), "CX 0 2 1 3")

    def test_reset_all_supported_bases(self):
        for basis in ("X", "Y", "Z"):
            with self.subTest(basis=basis):
                circuit = RCircuit(Register(1, "q"))
                circuit.reset(circuit.registers["q"], basis)
                expected = "R 0" if basis == "Z" else f"R{basis} 0"
                self.assertEqual(str(circuit.circuit), expected)

    def test_reset_rejects_unknown_basis(self):
        with self.assertRaises(AssertionError):
            self.circuit.reset(self.data, "A")

    def test_wait_adds_tick_with_microseconds_tag(self):
        self.circuit.wait(1.25)
        self.assertEqual(str(self.circuit.circuit), 'TICK[1.25us]')

    def test_aod_pickup_and_drop_tags(self):
        self.circuit.aod_pickup(self.data[[1, 0]])
        self.assertEqual(
            [(q.register.name, q.index) for q in self.circuit.aod.qubits],
            [("data", 1), ("data", 0)],
        )
        self.assertIn('AOD:(1, 0)', str(self.circuit.circuit))
        self.circuit.aod_drop()
        self.assertEqual(len(self.circuit.aod), 0)
        self.assertIn("AOD:()", str(self.circuit.circuit))

    def test_measure_creates_sequential_record_and_circuit_gate(self):
        record = self.circuit.measure(self.data)
        self.assertIsInstance(record, Record)
        self.assertEqual(record.ids, [0, 1])
        self.assertEqual(len(self.circuit.records), 1)
        self.assertEqual(str(self.circuit.circuit), "M 0 1")

    def test_measure_supported_bases(self):
        for basis in ("X", "Y", "Z"):
            with self.subTest(basis=basis):
                circuit = RCircuit(Register(1, "q"))
                record = circuit.measure(circuit.registers["q"], basis)
                self.assertEqual(record.ids, [0])
                expected = "M 0" if basis == "Z" else f"M{basis} 0"
                self.assertEqual(str(circuit.circuit), expected)

    def test_measure_rejects_unknown_basis(self):
        with self.assertRaises(AssertionError):
            self.circuit.measure(self.data, "A")

    def test_measure_relabel_assigns_requested_record_ids(self):
        record = self.circuit.measure(self.data, relabel=[1, 0])
        self.assertEqual(record.ids, [1, 0])

        second = self.circuit.measure(self.ancilla, relabel=[1, 0])
        self.assertEqual(second.ids, [3, 2])
        self.assertEqual(len(self.circuit.records), 2)

    def test_measure_relabel_requires_matching_length(self):
        with self.assertRaises(AssertionError):
            self.circuit.measure(self.data, relabel=[0])

    def test_add_detector_resolves_record_to_rec_targets(self):
        record = self.circuit.measure(self.data)
        self.circuit.add_detector(record)
        self.assertEqual(str(self.circuit.circuit), "M 0 1\nDETECTOR rec[-2] rec[-1]")

    def test_detector_for_second_measurement_uses_latest_rec_targets(self):
        self.circuit.measure(self.data)
        second = self.circuit.measure(self.ancilla)
        self.circuit.add_detector(second)
        self.assertEqual(str(self.circuit.circuit), "M 0 1 2 3\nDETECTOR rec[-2] rec[-1]")

    def test_relabelled_records_resolve_to_actual_measurement_positions(self):
        first = self.circuit.measure(self.data, relabel=[1, 0])
        second = self.circuit.measure(self.ancilla, relabel=[1, 0])

        self.assertEqual(first.ids, [1, 0])
        self.assertEqual(second.ids, [3, 2])

        self.circuit.add_detector(first)
        self.circuit.add_detector(second)

        self.assertEqual(
            str(self.circuit.circuit),
            "M 0 1 2 3\nDETECTOR rec[-4] rec[-3]\n"
            "DETECTOR rec[-2] rec[-1]",
        )

    def test_relabel_must_be_a_permutation_of_local_record_indices(self):
        with self.assertRaises(AssertionError):
            self.circuit.measure(self.data, relabel=[0, 0])
        with self.assertRaises(AssertionError):
            self.circuit.measure(self.data, relabel=[0, 2])

    def test_add_conditional_pauli_pairs_rec_and_qubit_targets(self):
        control = self.circuit.measure(self.data)
        self.circuit.add_conditional_pauli("X", control, self.ancilla)
        self.assertEqual(
            str(self.circuit.circuit),
            "M 0 1\nCX rec[-2] 2 rec[-1] 3",
        )

    def test_add_observable_resolves_record_ids(self):
        record = self.circuit.measure(self.data)
        self.circuit.add_observable(7, record)
        self.assertEqual(
            str(self.circuit.circuit),
            "M 0 1\nOBSERVABLE_INCLUDE(7) rec[-2] rec[-1]",
        )

    def test_circuit_exposes_stim_circuit(self):
        self.assertIsInstance(self.circuit.circuit, stim.Circuit)


if __name__ == "__main__":
    unittest.main()
