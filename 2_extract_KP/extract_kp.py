#!/usr/bin/env python3
from binascii import hexlify
from typing import Optional

import click

from pulseview_reader import PulseViewTpmTransactionReader, Transaction
from tpmstream.spec.structures.constants import TPM_CC


@click.command()
@click.argument('csv_file', type=click.Path(exists=True, dir_okay=False))
def main(csv_file):
    """
    Extract the KP from TPM transaction data of a CSV file that was exported from PulseView or DSView SPI decoder
    """
    tpm_transaction_reader = PulseViewTpmTransactionReader(csv_file)
    click.echo(f"Found a total of {len(tpm_transaction_reader.messages)} TPM read & write messages in CSV file")

    transactions = tpm_transaction_reader.find_transactions()
    tx_unseal: Optional[Transaction] = None
    counter = 1
    for transaction in transactions:
        if transaction.command.commandCode == TPM_CC.Unseal:
            if tx_unseal is not None:
                click.echo("------------------------------------------------------")
            tx_unseal = transaction
            click.echo(
                f"#{counter}. Found TPM_CC.Unseal command in CSV data")
            counter += 1
            click.echo(tx_unseal)
            click.echo("Encrypted KP from TPM: ", nl=False)
            click.secho(hexlify(bytes(tx_unseal.response.parameters.outData.buffer)).decode('utf-8'), bold=True,
                        reverse=True)
    if tx_unseal is None:
        click.echo("I'm so sorry, but no TPM_CC.Unseal command not found in CSV file")


if __name__ == "__main__":
    main()
