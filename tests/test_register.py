import unittest

import stim

from src.circuitools.rcircuit import (
    Qubit,
    Record,
    Register,
)


class RegisterTests(unittest.TestCase):
    def setUp(self):
        self.register = Register(4, "q")

    def test_len(self):
        self.assertEqual(len(self.register), 4)

    def test_integer_slice_contains_qubit_from_this_register(self):
        qubit = self.register[2].qubits[0]
        self.assertIsInstance(qubit, Qubit)
        self.assertIs(qubit.register, self.register)
        self.assertEqual(qubit.index, 2)
        self.assertEqual(repr(qubit), 'Qubit("q", 2)')

    def test_full_and_iterable_slices(self):
        full = self.register[:]
        selected = self.register[[3, 1]]
        stepped = self.register[::2]
        self.assertEqual([q.index for q in full.qubits], [0, 1, 2, 3])
        self.assertEqual([q.index for q in selected.qubits], [3, 1])
        self.assertEqual([q.index for q in stepped.qubits], [0, 2])

    def test_slice_bounds_are_checked(self):
        with self.assertRaises(AssertionError):
            self.register[-1]
        with self.assertRaises(AssertionError):
            self.register[4]

    def test_register_can_be_added_to_register(self):
        first = Register(2, "a")
        second = Register(2, "b")
        combined = first + second
        self.assertEqual([q.register.name for q in combined.qubits], ["a", "a", "b", "b"])
        self.assertEqual([q.index for q in combined.qubits], [0, 1, 0, 1])


class QubitSliceTests(unittest.TestCase):
    def setUp(self):
        self.register = Register(4, "q")
        self.slice = self.register[:]

    def test_len_iteration_indexing_and_repr(self):
        self.assertEqual(len(self.slice), 4)
        self.assertEqual([q.index for q in self.slice.qubits], [0, 1, 2, 3])
        self.assertEqual([q.index for q in self.slice[[3, 1]].qubits], [3, 1])
        self.assertEqual(repr(self.slice), "QubitSlice[q0, q1, q2, q3]")

    def test_slice_bounds_are_checked(self):
        with self.assertRaises(AssertionError):
            self.slice[-1]
        with self.assertRaises(AssertionError):
            self.slice[4]

    def test_add_and_shift_operations(self):
        first = self.register[[0, 1]]
        second = self.register[[2, 3]]
        self.assertEqual([q.index for q in (first + second).qubits], [0, 1, 2, 3])
        self.assertEqual([q.index for q in (self.slice << 1).qubits], [1, 2, 3, 0])
        self.assertEqual([q.index for q in (self.slice >> 1).qubits], [3, 0, 1, 2])

    def test_register_addition_returns_combined_slice(self):
        combined = self.register[[0, 1]] + Register(2, "r")
        self.assertEqual(
            [(q.register.name, q.index) for q in combined.qubits],
            [("q", 0), ("q", 1), ("r", 0), ("r", 1)],
        )


class RecordTests(unittest.TestCase):
    def setUp(self):
        self.record = Record([10, 20, 30])

    def test_len_indexing_and_string(self):
        self.assertEqual(len(self.record), 3)
        self.assertEqual(self.record[1].ids, [20])
        self.assertEqual(self.record[[2, 0]].ids, [30, 10])
        self.assertEqual(str(self.record), "Record([10, 20, 30])")

    def test_slice_selection(self):
        self.assertEqual(self.record[1:].ids, [20, 30])
        self.assertEqual(self.record[::2].ids, [10, 30])

    def test_record_bounds_are_checked(self):
        with self.assertRaises(AssertionError):
            self.record[-1]
        with self.assertRaises(AssertionError):
            self.record[3]

    def test_record_addition(self):
        combined = self.record + Record([40])
        self.assertEqual(combined.ids, [10, 20, 30, 40])
