# Extracted from MMC 0.9.7, Copyright (C) 2022 Mit Bailey, GPL-3.0-or-later.
"""Rule editor for the original optional filter panel."""
from functools import partial

from PyQt5.QtGui import QFont
from PyQt5.QtWidgets import (QDoubleSpinBox, QHBoxLayout, QLabel, QPushButton,
                             QSizePolicy, QSpacerItem, QSpinBox)
from utilities import log


class FilterRules:
    def __init__(self, layout, button):
        self.scroll_area_layout = layout
        self.filter_rows = []
        self.filter_positions = []
        self.filter_steps = []
        self.filter_remove_buttons = []
        self.filter_apply_buttons = []
        self.filter_labels = []
        button.clicked.connect(self.new_filter_wheel_rule)
        self.new_filter_wheel_rule()

    def new_filter_wheel_rule(self):
        geq_label: QLabel = QLabel('≥')
        geq_label.setMaximumWidth(13)
        geq_label.setMaximumHeight(29)
        font = QFont()
        font.setPointSize(14)
        font.setBold(False)
        geq_label.setFont(font)

        goto_label: QLabel = QLabel('nm, go to step')
        goto_label.setMaximumWidth(99)
        goto_label.setMaximumHeight(29)
        font = QFont()
        font.setPointSize(12)
        font.setBold(False)
        goto_label.setFont(font)

        enact_button: QPushButton = QPushButton('ENACT')
        enact_button.setMaximumWidth(75)
        enact_button.setMaximumHeight(29)
        enact_button.clicked.connect(partial(self.enact_filter_wheel_rule, enact_button))
        self.filter_apply_buttons.append(enact_button)

        remove_button: QPushButton = QPushButton('-')
        remove_button.setMaximumWidth(29)
        remove_button.setMaximumHeight(29)
        self.filter_remove_buttons.append(remove_button)
        remove_button.clicked.connect(
            partial(self.del_filter_wheel_rule, self.filter_apply_buttons[-1]))
        log.info('Rule added at index:', len(
            self.filter_remove_buttons) - 1)

        rule_set_spinbox: QDoubleSpinBox = QDoubleSpinBox()
        rule_set_spinbox.setRange(0, 9999)
        rule_set_spinbox.setDecimals(2)
        rule_set_spinbox.setMaximumWidth(89)
        rule_set_spinbox.setMaximumHeight(27)
        self.filter_positions.append(rule_set_spinbox)

        rule_step_spinbox: QSpinBox = QSpinBox()
        rule_step_spinbox.setRange(0, 9999999)
        rule_step_spinbox.setMaximumWidth(84)
        rule_step_spinbox.setMaximumHeight(27)
        self.filter_steps.append(rule_step_spinbox)

        hspacer: QSpacerItem = QSpacerItem(
            20, 40, QSizePolicy.Expanding, QSizePolicy.Minimum)

        layout = QHBoxLayout()
        layout.addWidget(geq_label)
        layout.addWidget(rule_set_spinbox)
        layout.addWidget(goto_label)
        layout.addWidget(rule_step_spinbox)
        layout.addWidget(enact_button)
        layout.addItem(hspacer)
        layout.addWidget(remove_button)

        log.debug(layout.spacing())

        self.filter_labels.append([geq_label, goto_label])

        self.filter_rows.append(layout)
        self.scroll_area_layout.addLayout(layout)

    def enact_filter_wheel_rule(self, button):
        index = self.filter_apply_buttons.index(button)
        log.info("Filter rule", self.filter_positions[index].value(), self.filter_steps[index].value())

    def del_filter_wheel_rule(self, index_finder):
        index = self.filter_apply_buttons.index(index_finder)

        log.info('Rule removed at index:', index)

        self.filter_apply_buttons[index].setParent(None)
        del self.filter_apply_buttons[index]

        log.debug('len', len(self.filter_remove_buttons))
        log.debug('index', index)
        self.filter_remove_buttons[index].setParent(None)
        del self.filter_remove_buttons[index]

        self.filter_positions[index].setParent(None)
        del self.filter_positions[index]

        self.filter_steps[index].setParent(None)
        del self.filter_steps[index]

        self.filter_labels[index][0].setParent(None)
        self.filter_labels[index][1].setParent(None)
        del self.filter_labels[index]

        self.scroll_area_layout.removeItem(
            self.filter_rows[index])
        del self.filter_rows[index]
