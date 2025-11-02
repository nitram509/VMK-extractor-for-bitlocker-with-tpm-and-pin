import os
from pathlib import Path
from typing import List
from unittest import TestCase

from pulseview_reader import PulseViewTpmTransactionReader


class TestPulseViewTpmTransactionReader(TestCase):

    def test_fifo_data_for_a_write_command_is_complete_even_when_read_happens_in_parallel(self):
        test_data = self._load_test_data("one-small-write-message.csv")
        reader = PulseViewTpmTransactionReader(test_data)
        assert len(reader.messages) == 1
        assert reader.messages[0].register == "TPM_DATA_FIFO_0"
        assert reader.messages[0].direction == "Write"
        assert reader.messages[0].raw_data == bytes.fromhex("80010000000e0000017381000001")

    def test_tpm_data_fifo_is_complete_even_when_other_reads_happen_in_between(self):
        test_data = self._load_test_data("one-large-read-message.csv")
        reader = PulseViewTpmTransactionReader(test_data)
        assert len(reader.messages) == 1
        assert reader.messages[0].register == "TPM_DATA_FIFO_0"
        assert reader.messages[0].direction == "Read"
        assert reader.messages[0].raw_data == bytes.fromhex(
            "80010000016e00000000011a0001000b00030472000000060080004300100800000000000100caf071cc0e9352c3786cb10bdac0bd0201543ad869dfc833d9b3b5d4819e6ace887b6f3026c8fbb0b10b6f4c407637f71f3b892a3d3da1de1a1fa55c927692ee1c622664b0a184f6a32509d353653d43bbf44e1667ce0cec1aecd2ae0a0c99ffa83ecb4458bc91627591e9e06340c713cfffa1031ac62e97d228fc3be75d4c6500bb584981e70489e83bfc638717c69bfeb5f66f8f1f94f2b8da51500645252d2e6a232555ce16bf7c60156902ff0edc9e3fbf791d04008fecc75efba113d5c1b5d313d32e871996a383ead33972ecf2cc122d746cba1cce45cadea5ecce3af92fecc335248259e1a9c4eba9afacd502aeabb463509e23fbb63cfd0de62bafdd0022000bdf5366e3b81bcfa67c735cbed0296e7f97bf6923d509c2b95f18f379cbe33ddb0022000bb468e7d8a327ada6f56720201cb00a9d5375d25ee7e715bebb2699539264b612")

    def test_when_read_and_write_direction_changes_messages_are_separate(self):
        test_data = self._load_test_data("two-write-and-one-read-message.csv")
        reader = PulseViewTpmTransactionReader(test_data)

        assert len(reader.messages) == 3
        assert reader.messages[0].direction == "Write"
        assert reader.messages[1].direction == "Read"
        assert reader.messages[2].direction == "Write"

    def test_find_transactions(self):
        """
            The test file 'dslogic-tpm-pin.csv' originates from
            https://github.com/en4rab/SPITkey/blob/ad80b2070e754a452927c5f13822b5d74cc0419f/testdata/dslogic-TPMandPIN/dslogic-tpm-pin.csv
        """
        test_data = self._load_test_data("dslogic-tpm-pin.csv")
        reader = PulseViewTpmTransactionReader(test_data)

        transactions = reader.find_transactions()

        assert len(transactions) == 58

    @staticmethod
    def _load_test_data(filename: str) -> List[str]:
        full_name = Path(os.path.dirname(__file__)) / "test-tpm-transactions" / filename
        with open(full_name, "r") as f:
            return f.readlines()
