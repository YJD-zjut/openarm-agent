"""Same E1 instructions on a fresh scene, simulated contact-paced lower only."""
from .episode import Layout, main
from .support import ContactClock
from rua_r05m.session_binding import fingerprint


class Paced(Layout):
    sim_class = ContactClock

    def setup(self):
        cfg, api, task, limit = super().setup()
        cfg.update(case='R08-separated-north')
        cfg['objects'][1] = [.053, .078, -.09, 'blue']
        self.digest = fingerprint(cfg)
        return cfg, api, task, limit


if __name__ == '__main__':
    assert Paced.sim_class.__mro__[-len(Layout.sim_class.__mro__):] == Layout.sim_class.__mro__
    assert all(getattr(ContactClock, name) is getattr(Layout.sim_class, name)
               for name in ('dispatch','place','release','latch_guard','_integrate'))
    main(Paced)
