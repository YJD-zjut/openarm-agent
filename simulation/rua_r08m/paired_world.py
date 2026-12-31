"""R08 fresh layout. No contacts, actions or scoring decisions are encoded here."""
from rua_r05m.session_binding import fingerprint
from .observed_motion import Predicted
from .episode import main


class West:
    def setup(self):
        cfg,api,task,limit=super().setup()
        # R06 SeparatedWorld's second XY in table coordinates. Keep the E3
        # second object's orientation, both colors, dimensions and first pose.
        cfg.update(case='R08-separated-west')
        cfg['objects'][1][:2]=[-.115,-.036]
        self.digest=fingerprint(cfg)
        return cfg,api,task,limit


class Base(West,Predicted):
    pass


if __name__=='__main__':
    main(Base)
