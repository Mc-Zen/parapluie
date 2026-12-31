import unittest

import stim

from src.parapluie.noise_model import GateInfo, NoiseModel


class NoiseModelTests(unittest.TestCase):
    def test_no_noise_returns_equivalent_circuit(self):
        source = stim.Circuit()
        source.append("H", [0])
        source.append("CX", [0, 1])

        result = NoiseModel().apply(source)

        self.assertEqual(str(result), str(source))

    def test_single_qubit_tuple_noise_is_appended(self):
        source = stim.Circuit("H 0")
        model = NoiseModel(single_qubit=("DEPOLARIZE1", 0.125))

        result = model.apply(source)

        self.assertEqual(
            str(result),
            "H 0\nDEPOLARIZE1(0.125) 0",
        )

    def test_two_qubit_tuple_noise_is_appended_to_pair_targets(self):
        source = stim.Circuit("CX 0 1")
        model = NoiseModel(two_qubit=("DEPOLARIZE2", 0.25))

        result = model.apply(source)

        self.assertEqual(
            str(result),
            "CX 0 1\nDEPOLARIZE2(0.25) 0 1",
        )

    def test_reset_tuple_noise_is_appended_as_init_noise(self):
        source = stim.Circuit("R 0")
        model = NoiseModel(init=("X_ERROR", 0.05))

        result = model.apply(source)

        self.assertEqual(str(result), "R 0\nX_ERROR(0.05) 0")

    def test_repeat_block_has_noise_added_per_iteration(self):
        body = stim.Circuit("R 0\nH 1\nCX 1 2")
        source = stim.Circuit()
        source.append(stim.CircuitRepeatBlock(3, body))

        model = NoiseModel(
            init=("X_ERROR", 0.05),
            single_qubit=("DEPOLARIZE1", 0.01),
            two_qubit=("DEPOLARIZE2", 0.02),
        )
        result = model.apply(source)

        expected_iteration = (
            "R 0\n"
            "X_ERROR(0.05) 0\n"
            "H 1\n"
            "DEPOLARIZE1(0.01) 1\n"
            "CX 1 2\n"
            "DEPOLARIZE2(0.02) 1 2"
        )
        self.assertEqual(str(result), "\n".join([expected_iteration] * 3))

    def test_repeat_block_preserves_instructions_outside_body(self):
        body = stim.Circuit("H 0")
        source = stim.Circuit("R 0")
        source.append(stim.CircuitRepeatBlock(2, body))
        source.append("CX", [0, 1])

        result = NoiseModel(
            init=("X_ERROR", 0.01),
            single_qubit=("DEPOLARIZE1", 0.02),
            two_qubit=("DEPOLARIZE2", 0.03),
        ).apply(source)

        self.assertTrue(str(result).startswith("R 0\nX_ERROR(0.01) 0\n"))
        self.assertIn("H 0 0\nDEPOLARIZE1(0.02) 0 0\n", str(result))
        self.assertTrue(str(result).endswith("CX 0 1\nDEPOLARIZE2(0.03) 0 1"))

    def test_nested_repeat_blocks_have_noise_added(self):
        inner = stim.Circuit("H 0")
        middle = stim.Circuit()
        middle.append(stim.CircuitRepeatBlock(4, inner))
        source = stim.Circuit()
        source.append(stim.CircuitRepeatBlock(2, middle))

        result = NoiseModel(
            single_qubit=("DEPOLARIZE1", 0.25),
        ).apply(source)

        targets = " ".join(["0"] * 8)
        self.assertEqual(str(result), f"H {targets}\nDEPOLARIZE1(0.25) {targets}")

    def test_repeat_block_idle_noise_receives_tick_duration_and_age(self):
        body = stim.Circuit()
        body.append("I", [0, 1], tag="AOD:()")
        body.append("TICK", [], tag="250ns")
        source = stim.Circuit()
        source.append(stim.CircuitRepeatBlock(5, body))
        calls = []

        def idle(circuit, gate_info):
            calls.append(gate_info)
            circuit.append("Z_ERROR", gate_info.targets, 0.01)

        result = NoiseModel(idle=idle).apply(source)

        self.assertEqual(len(calls), 5)
        for iteration, gate_info in enumerate(calls):
            self.assertAlmostEqual(gate_info.seconds, 250e-9, delta=1e-15)
            self.assertEqual(len(gate_info.qubit_age), 2)
            for age in gate_info.qubit_age:
                self.assertAlmostEqual(age, iteration * 250e-9, delta=1e-15)
        self.assertEqual(str(result).count("Z_ERROR(0.01) 0 1"), 5)

    def test_existing_noisy_gate_is_not_augmented(self):
        source = stim.Circuit("DEPOLARIZE1(0.1) 0")
        model = NoiseModel(
            single_qubit=("DEPOLARIZE1", 0.2),
            init=("X_ERROR", 0.3),
        )

        result = model.apply(source)

        self.assertEqual(str(result), str(source))

    def test_callable_noise_receives_gate_info_and_seconds(self):
        calls = []

        def noise(circuit, gate_info):
            calls.append(gate_info)
            circuit.append("Z_ERROR", gate_info.targets, 0.01)

        source = stim.Circuit()
        source.append("I", [0], tag="AOD:()")
        source.append("TICK", [], tag="10us")
        model = NoiseModel(idle=noise)

        result = model.apply(source)

        self.assertEqual(len(calls), 1)
        self.assertIsInstance(calls[0], GateInfo)
        self.assertEqual(calls[0].name, "TICK")
        self.assertEqual([target.value for target in calls[0].targets], [0])
        self.assertAlmostEqual(calls[0].seconds, 10e-6)
        self.assertIn("Z_ERROR(0.01) 0", str(result))

    def test_callable_gate_noise_receives_name_and_targets(self):
        calls = []

        def noise(circuit, gate_info):
            calls.append(gate_info)
            circuit.append("Z_ERROR", gate_info.targets, 0.01)

        source = stim.Circuit("""
            R 0
            H 1
            CX 1 2
        """)

        model = NoiseModel(
            init=noise,
            single_qubit=noise,
            two_qubit=noise,
        )
        model.apply(source)

        self.assertEqual([gate_info.name for gate_info in calls], ["R", "H", "CX"])
        self.assertEqual(
            [[target.value for target in gate_info.targets] for gate_info in calls],
            [[0], [1], [1, 2]],
        )
        self.assertTrue(all(gate_info.seconds == 0.0 for gate_info in calls))

    def test_qubit_age_tracks_time_and_reinitialization(self):
        source = stim.Circuit("""
            H[1us] 0
            TICK[1us]
            R 0
            X 1
            M[1us] 1
            H 0
        """)
        ages = []

        def capture_age(_, gate_info):
            ages.append(gate_info.qubit_age)

        NoiseModel(single_qubit=capture_age).apply(source)

        self.assertEqual(ages, [[0.0, 0.0], [0.0, 2e-6], [1e-6, 0.0]])

    def test_idle_tick_supports_seconds_prefixes(self):
        source = stim.Circuit()
        source.append("I", [0, 1, 2], tag="AOD:()")
        source.append("TICK", [], tag="2ns")
        source.append("TICK", [], tag="3us")
        source.append("TICK", [], tag="4ms")
        source.append("TICK", [], tag="5s")
        times = []

        def noise(circuit, gate_info):
            times.append(gate_info.seconds)

        result = NoiseModel(idle=noise).apply(source)

        self.assertEqual(str(result), str(source))
        self.assertEqual(times, [2e-9, 3e-6, 4e-3, 5.0])

    def test_unknown_or_untagged_tick_does_not_apply_idle_noise(self):
        source = stim.Circuit()
        source.append("TICK")
        source.append("TICK", [], tag="invalid")

        result = NoiseModel(
            idle=("DEPOLARIZE1", 0.1),
        ).apply(source)

        self.assertEqual(str(result), str(source))

    def test_aod_pickup_applies_idle_to_separate_aod_qubits(self):
        source = stim.Circuit()
        source.append("I", [0, 1, 2], tag="AOD:(1)")
        source.append("TICK", [], tag="10us")

        model = NoiseModel(
            idle=("DEPOLARIZE1", 0.1),
            idle_aod=("DEPOLARIZE1", 0.2),
            single_qubit=("X_ERROR", 0.9),
        )

        result = model.apply(source)

        self.assertNotIn("X_ERROR", str(result))
        self.assertIn("DEPOLARIZE1(0.1) 0 2", str(result))
        self.assertIn("DEPOLARIZE1(0.2) 1", str(result))

    def test_aod_drop_clears_aod_set_before_next_tick(self):
        source = stim.Circuit()
        source.append("I", [0, 1, 2], tag="AOD:(1)")
        source.append("I", [], tag="AOD:()")
        source.append("TICK", [], tag="1us")

        model = NoiseModel(
            idle=("DEPOLARIZE1", 0.1),
            idle_aod=("DEPOLARIZE1", 0.2),
        )

        result = model.apply(source)

        self.assertNotIn("DEPOLARIZE1(0.2)", str(result))
        self.assertIn("DEPOLARIZE1(0.1) 0 1 2", str(result))

    def test_idle_aod_falls_back_to_idle_noise(self):
        source = stim.Circuit()
        source.append("I", [0, 1, 2], tag="AOD:(1)")
        source.append("TICK", [], tag="1us")

        result = NoiseModel(idle=("DEPOLARIZE1", 0.1)).apply(source)

        self.assertIn("DEPOLARIZE1(0.1) 0 2 1", str(result))

    def test_callable_idle_receives_seconds_for_each_aod_group(self):
        calls = []

        def noise(circuit, gate_info):
            calls.append((
                [target.value for target in gate_info.targets],
                gate_info.seconds,
            ))

        source = stim.Circuit()
        source.append("I", [0, 1, 2], tag="AOD:(1)")
        source.append("TICK", [], tag="250ns")

        NoiseModel(idle=noise, idle_aod=noise).apply(source)

        self.assertEqual(calls[0][0], [0, 2])
        self.assertEqual(calls[1][0], [1])
        self.assertAlmostEqual(calls[0][1], 250e-9)
        self.assertAlmostEqual(calls[1][1], 250e-9)

    def test_dephasing_preset_appends_z_error(self):
        source = stim.Circuit("H 0")
        model = NoiseModel(single_qubit=NoiseModel.dephasing(0.01))

        result = model.apply(source)

        self.assertEqual(str(result), "H 0\nZ_ERROR(0.01) 0")

    def test_time_dephasing_preset_uses_tick_duration(self):
        source = stim.Circuit()
        source.append("I", [0], tag="AOD:()")
        source.append("TICK", [], tag="10ms")
        model = NoiseModel(idle=NoiseModel.time_dephasing(20e-3))

        result = model.apply(source)

        probability = (1 - 2.718281828459045**-0.5) / 2
        self.assertIn(f"Z_ERROR({probability:.6f}) 0", str(result))

    def test_depolarizing_preset_handles_single_two_qubit_and_idle(self):
        source = stim.Circuit()
        source.append("I", [0], tag="AOD:()")
        source.append("TICK", [], tag="1us")
        source.append("H", [0])
        source.append("CX", [0, 1])

        model = NoiseModel(
            idle=NoiseModel.depolarizing(0.01),
            single_qubit=NoiseModel.depolarizing(0.02),
            two_qubit=NoiseModel.depolarizing(0.03),
        )
        result = model.apply(source)

        self.assertIn("DEPOLARIZE1(0.01) 0", str(result))
        self.assertIn("DEPOLARIZE1(0.02) 0", str(result))
        self.assertIn("DEPOLARIZE2(0.03) 0 1", str(result))

    def test_state_preparation_preset_distinguishes_reset_bases(self):
        source = stim.Circuit("R 0\nRX 1")
        model = NoiseModel(init=NoiseModel.state_preparation(0.04))

        result = model.apply(source)

        self.assertIn("X_ERROR(0.04) 0", str(result))
        self.assertIn("Z_ERROR(0.04) 1", str(result))

    def test_timed_gate_applies_gate_and_idle_noise(self):
        source = stim.Circuit()
        source.append("H", [0], tag="100us")
        source.append("CX", [0, 2])

        model = NoiseModel(
            idle=("DEPOLARIZE1", 0.01),
            single_qubit=("DEPOLARIZE1", 0.02),
        )

        result = model.apply(source)

        self.assertIn("H[100us] 0", str(result))
        self.assertIn("DEPOLARIZE1(0.02) 0", str(result))
        self.assertIn("DEPOLARIZE1(0.01) 1 2", str(result))

    def test_multiple_aod_qubits_get_separate_idle_noise(self):
        source = stim.Circuit()
        source.append("I", [0, 1, 2, 3], tag="AOD:(1, 3)")
        source.append("TICK", [], tag="2ms")

        result = NoiseModel(
            idle=("DEPOLARIZE1", 0.01),
            idle_aod=("DEPOLARIZE1", 0.02),
        ).apply(source)

        self.assertIn("DEPOLARIZE1(0.01) 0 2", str(result))
        self.assertIn("DEPOLARIZE1(0.02) 1 3", str(result))

    def test_tuple_noise_accepts_iterable_arguments(self):
        source = stim.Circuit("H 0")
        model = NoiseModel(
            single_qubit=("PAULI_CHANNEL_1", (0.01, 0.02, 0.03))
        )

        result = model.apply(source)

        self.assertIn(
            "PAULI_CHANNEL_1(0.01, 0.02, 0.03) 0",
            str(result),
        )

    def test_state_preparation_preset_handles_rz_reset(self):
        source = stim.Circuit("RZ 0")
        model = NoiseModel(init=NoiseModel.state_preparation(0.04))

        result = model.apply(source)

        self.assertIn("X_ERROR(0.04) 0", str(result))


if __name__ == "__main__":
    unittest.main()
