"""Optional body-relative reading of an existing preview. No new simulator access."""
from math import hypot, isfinite

def relative_placement(value):
    if not isinstance(value,dict) or value.get("executed") is not False or value.get("error"):
        return value
    g=value.get("geometry")
    if not isinstance(g,dict) or g.get("frame")!="base" or g.get("units")!="m":
        return value
    try:
        x,y=g["requested_xy"]
        tx,ty,tz=g["current_tcp"]
        sx,sy,sz=g["shoulder_axis_point"]
        high,low=g["high_low_min_wrist_distance"]
        bound=g["shoulder_to_wrist_upper_bound"]
        if not all(type(v) in (int,float) and isfinite(v)
                   for v in (x,y,tx,ty,tz,sx,sy,sz,high,low,bound)):
            return value
        if min(high,low,bound)<0:
            return value
        metrics=dict(base_xy_from_current_tcp_m=[x-tx,y-ty],
                     horizontal_distance_to_tcp_m=hypot(x-tx,y-ty),
                     horizontal_distance_to_shoulder_axis_point_m=hypot(x-sx,y-sy),
                     high_low_wrist_bound_margin_m=[bound-high,bound-low])
        if not all(isfinite(v) for a in metrics.values() for v in (a if isinstance(a,list) else [a])):
            return value
    except (KeyError,TypeError,ValueError,OverflowError):
        return value
    return dict(value,relative_geometry=dict(**metrics,
        scope="Base XY only; changing XY does not set height. Negative margin: nominal wrist distance beyond chain bound for this tilt under any yaw. Nonnegative does not imply a route, support or release."))
