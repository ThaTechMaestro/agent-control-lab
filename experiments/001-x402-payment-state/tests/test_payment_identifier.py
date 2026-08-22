import sys
from pathlib import Path
import unittest


EXPERIMENT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(EXPERIMENT_DIR))

import agent  # noqa: E402


class PaymentIdentifierTest(unittest.TestCase):
    def test_adds_identifier_to_advertised_extension(self) -> None:
        payload = {
            "extensions": {
                agent.PAYMENT_IDENTIFIER_EXTENSION: {
                    "info": {"required": True},
                }
            }
        }

        result = agent._apply_payment_identifier(
            payload,
            "pay_1234567890abcdef1234567890abcdef",
        )

        self.assertEqual(
            result["extensions"][agent.PAYMENT_IDENTIFIER_EXTENSION]["info"]["id"],
            "pay_1234567890abcdef1234567890abcdef",
        )

    def test_requires_seller_advertisement(self) -> None:
        with self.assertRaisesRegex(RuntimeError, "did not advertise"):
            agent._apply_payment_identifier(
                {"extensions": {}},
                "pay_1234567890abcdef1234567890abcdef",
            )

    def test_rejects_invalid_identifier(self) -> None:
        payload = {
            "extensions": {
                agent.PAYMENT_IDENTIFIER_EXTENSION: {
                    "info": {"required": True},
                }
            }
        }

        with self.assertRaisesRegex(RuntimeError, "16-128 characters"):
            agent._apply_payment_identifier(payload, "short")


if __name__ == "__main__":
    unittest.main()
