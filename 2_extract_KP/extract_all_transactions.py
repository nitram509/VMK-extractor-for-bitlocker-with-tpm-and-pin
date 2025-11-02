#!/usr/bin/env python3
import click

from pulseview_reader import PulseViewTpmTransactionReader


@click.command()
@click.argument('csv_file', type=click.Path(exists=True, dir_okay=False))
def main(csv_file):
    """
    Extract and show all TPM transaction data of CSV file that was exported from PulseView or DSView SPI decoder.
    Optional: you can copy&paste the bytes and decode them here https://joholl.github.io/tpmstream-web/
    """
    tpm_transaction_reader = PulseViewTpmTransactionReader(csv_file)
    click.echo(f"Found a total of {len(tpm_transaction_reader.messages)} TPM read & write messages in CSV file, "
               f"which compose the following transactions:")
    for idx, tx in enumerate(tpm_transaction_reader.find_transactions()):
        click.echo(f"--- ({idx + 1}) ---------------------------------------------------")
        click.echo(tx)


if __name__ == "__main__":
    main()
