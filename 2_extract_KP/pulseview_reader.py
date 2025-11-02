import csv
import re
from binascii import hexlify
from typing import List, Union, Iterable, Optional

import click

from tpmstream.common.object import events_to_obj
from tpmstream.io.binary.marshal import marshal as tpm_marshal
from tpmstream.spec.commands import Command, Response

READ = "Read"
WRITE = "Write"
WAIT = "Wait"


class TpmMessage:
    start_id: int = None
    start_time: str = None
    direction: str = None
    raw_data: Optional[bytes] = None
    event: Optional[object] = None
    register: Optional[str] = None

    def __init__(self, start_id: Union[str, int], start_time: str, direction: str) -> None:
        if isinstance(start_id, str):
            self.start_id = int(start_id.strip())
        else:
            self.start_id = start_id
        self.start_time = start_time
        self.direction = direction

    def extend(self, data: bytes):
        if self.raw_data is None:
            self.raw_data = data
        else:
            self.raw_data += data

    def set_register(self, register: str):
        if self.register is None or self.register == register:
            self.register = register
        else:
            raise ValueError(
                f"Register is immutable; already set to {self.register}, and can't be changed to {register}")

    def __repr__(self) -> str:
        return f"TPM-Message: {self.direction} - {self.register} > {hexlify(bytes(self.raw_data)).decode('utf-8')}"


class Transaction:
    command: Command = None
    response: Response = None
    command_message: TpmMessage = None
    response_message: TpmMessage = None
    broken: bool = False
    command_parse_error: Optional[Exception] = None
    response_parse_error: Optional[Exception] = None

    def __init__(self, command: TpmMessage, response: TpmMessage) -> None:
        self.command_message = command
        self.response_message = response
        try:
            events = tpm_marshal(tpm_type=Command, buffer=self.command_message.raw_data)
            self.command = events_to_obj(events)
        except Exception as e:
            self.broken = True
            self.command_parse_error = e
            click.echo(f"WARNING: command parsing failed: {e}")

        if not self.broken:
            try:
                events = tpm_marshal(tpm_type=Response, buffer=self.response_message.raw_data,
                                     command_code=self.command.commandCode)
                self.response = events_to_obj(events, command_code=self.command.commandCode)
            except Exception as e:
                self.broken = True
                self.command_parse_error = e
                click.echo(f"WARNING: response parsing failed: {e}")

    def __repr__(self) -> str:
        if not self.broken:
            m = f"""Transaction Command Code : {self.command.commandCode}
Command (id,time,raw)    : {self.command_message.start_id}, {self.command_message.start_time}, {hexlify(bytes(self.command_message.raw_data)).decode('utf-8')}
Response (id,time,raw)   : {self.response_message.start_id}, {self.response_message.start_time}, {hexlify(bytes(self.response_message.raw_data)).decode('utf-8')}
"""
        else:
            m = f"Broken Transaction!      : {self.command.commandCode if self.command else 'command missing'}\n"
            if self.command_parse_error:
                m += f"Command parsing error    : {self.command_parse_error}\n"
            else:
                m += f"Command (id,time,raw)    : {self.command_message.start_id}, {self.command_message.start_time}, {hexlify(bytes(self.command_message.raw_data)).decode('utf-8')}"
            if self.response_parse_error:
                m += f"Response parsing error   : {self.response_parse_error}\n"
            else:
                m += f"Response (id,time,raw)   : {self.response_message.start_id}, {self.response_message.start_time}, {hexlify(bytes(self.response_message.raw_data)).decode('utf-8')}"
        return m


class PulseViewTpmTransactionReader:
    transactions: List[Transaction] = None
    messages: List[TpmMessage] = None

    def __init__(self, csv_file: Union[str, Iterable[str]]):
        """
        :param csv_file: a file name or an iterable of strings, which are the data
        """
        if isinstance(csv_file, str):
            with open(csv_file) as csvfile:
                csv_reader = csv.reader(csvfile)
                messages = self._find_tpm_data_fifo_0_messages(csv_reader)
        else:
            csv_reader = csv.reader(csv_file)
            messages = self._find_tpm_data_fifo_0_messages(csv_reader)
        self.messages = self._compact_consequent_messages(messages)

    @staticmethod
    def _find_tpm_data_fifo_0_messages(csv_reader) -> List[TpmMessage]:
        """
        A state-machine-based parser, which reads CSV records from PulseView/DSView TPM decoded data,
        and reconstructs TPM Messages. Supports 1..n bytes payload per message.
        Only messages with dof type TPM_DATA_FIFO_0 are returned.
        :param csv_reader:
        :return:
        """
        messages = []
        message: Optional[TpmMessage] = None
        for line_no, csv_row in enumerate(csv_reader):
            if len(csv_row) < 3:
                continue  # skip emtpy lines
            id_str, time_str, tpm_tx_str = csv_row
            if "id" in id_str.lower() or "time" in time_str.lower():
                continue  # skip header
            if tpm_tx_str == WAIT:
                continue  # skip Wait

            if tpm_tx_str == WRITE or tpm_tx_str == READ:
                direction = tpm_tx_str
                message = TpmMessage(id_str, time_str, direction)
                messages.append(message)
                continue  # next line

            if str(tpm_tx_str).startswith("Register:"):
                register = tpm_tx_str[len("Register:"):].strip()
                if message.register is not None:
                    click.echo(
                        f"WARNING: double setting of register not allowed, and ignored, see line #{line_no}: {id_str},{time_str},{tpm_tx_str}")
                    continue
                message.set_register(register)
                continue  # next line

            tpm_tx_str = tpm_tx_str.strip()
            raw_data = bytes.fromhex(tpm_tx_str)
            # asserting it's a hex value ...
            if not re.match(r"^\s*([0-9a-fA-F]+)\s*$", tpm_tx_str):
                raise AssertionError(f"Invalid hex value: {tpm_tx_str}")
            message.extend(raw_data)

        messages = list(filter(lambda m: m.register == "TPM_DATA_FIFO_0", messages))  # ignore non-fifo messages
        return list(messages)

    @staticmethod
    def _compact_consequent_messages(messages: List[TpmMessage]) -> List[TpmMessage]:
        result = []
        message: Optional[TpmMessage] = None
        for m in messages:
            if message is None:
                message = m
                result.append(message)
                continue

            if m.direction == message.direction:
                # extend prior message payload
                message.extend(m.raw_data)
            else:
                # a change in direction creates a new message
                message = m
                result.append(message)

        return result

    def find_transactions(self) -> List[Transaction]:
        if self.transactions is None:
            self.transactions = []
            last_command = None
            last_response = None
            for msg in self.messages:
                if msg.direction == WRITE:
                    last_command = msg
                elif msg.direction == READ:
                    last_response = msg
                else:
                    raise AssertionError(f"Unknown direction: {msg.direction}")
                if last_command is not None and last_response is not None:
                    tx = Transaction(last_command, last_response)
                    self.transactions.append(tx)
                    last_command = None
                    last_response = None
        return self.transactions
