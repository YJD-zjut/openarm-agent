"""Opt-in OpenArm development fixture. Never exposes object identity to the model."""
from rua_r06m.autonomous import PreviewRelocate


class TwoWorld(PreviewRelocate):
    def setup(self):
        cfg, api, prompt, budget = super().setup()
        cfg['case'] = 'R06-separated-pair'
        cfg['objects'].append([-.041, .014, -.1, 'red'])
        cfg['shapes09'].append(['box', [.05]*3])
        return cfg, api, prompt, budget
