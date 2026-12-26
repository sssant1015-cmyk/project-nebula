"""Android entry point for Project Nebula.

Android launches the ``Nebula`` package with ``runpy``. This file builds a
small Toga window with the 1% transaction fee calculator. It uses the same
Decimal fee rules as the desktop program.
"""

from __future__ import annotations

import toga
from toga.style import Pack

from .config import APP_NAME, APP_VERSION
from .fees import FeeError, calculate_fee, format_decimal


class NebulaFeeApp(toga.App):
    """One-screen transaction fee calculator."""

    def startup(self):
        self.main_window = toga.MainWindow(
            title=f"{APP_NAME} {APP_VERSION}")

        title = toga.Label(
            text=f"{APP_NAME} {APP_VERSION}",
            style=Pack(margin_bottom=10))

        self.amount_input = toga.TextInput(
            placeholder="e.g. 123.45",
            style=Pack(margin_bottom=8))
        self.percent_input = toga.TextInput(
            value="1",
            placeholder="Fee percentage",
            style=Pack(margin_bottom=8))

        self.result_label = toga.Label(
            text="",
            style=Pack(margin_top=12, margin_bottom=6))
        self.breakdown_label = toga.Label(
            text="",
            style=Pack(margin_bottom=6))
        self.total_label = toga.Label(text="")

        calculate_btn = toga.Button(
            text="Calculate Fee",
            on_press=self.calculate,
            style=Pack(margin_top=4))

        root = toga.Box(
            children=[
                title,
                toga.Label(text="Transaction amount:",
                           style=Pack(margin_bottom=2)),
                self.amount_input,
                toga.Label(text="Fee percentage:",
                           style=Pack(margin_bottom=2)),
                self.percent_input,
                calculate_btn,
                self.result_label,
                self.breakdown_label,
                self.total_label,
            ],
            style=Pack(direction="column", margin=16))

        self.main_window.content = root
        self.main_window.show()

    def calculate(self, button):
        """Show the fee breakdown for the entered amount."""
        amount_text = (self.amount_input.value or "").strip()
        percent_text = (self.percent_input.value or "").strip()
        if not amount_text:
            self._show_error("Enter a transaction amount.")
            return
        if not percent_text:
            percent_text = "1"

        try:
            breakdown = calculate_fee(amount_text, percent_text, True)
        except (FeeError, ValueError) as error:
            self._show_error(str(error))
            return

        self.result_label.text = (
            f"Fee: {format_decimal(breakdown.fee_amount)}  "
            f"Total: {format_decimal(breakdown.total)}")
        self.breakdown_label.text = (
            f"Original: {format_decimal(breakdown.original)}\n"
            f"Fee %: {format_decimal(breakdown.fee_percent, 4)}%\n"
            f"Fee amount: {format_decimal(breakdown.fee_amount)}")
        self.total_label.text = (
            f"Payable total: {format_decimal(breakdown.total)}")

    def _show_error(self, message):
        self.result_label.text = f"Error: {message}"
        self.breakdown_label.text = ""
        self.total_label.text = ""


def main():
    return NebulaFeeApp()


if __name__ == "__main__":
    main().main_loop()
