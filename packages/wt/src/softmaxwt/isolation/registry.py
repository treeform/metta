from softmaxwt.isolation.common import IsolationBackend
from softmaxwt.isolation.devcontainer import DevContainerBackend
from softmaxwt.isolation.nono import NonoBackend
from softmaxwt.isolation.raw import RawBackend
from softmaxwt.profile import IsolationMode


def get_isolation_backend(mode: IsolationMode) -> IsolationBackend:
    if mode == IsolationMode.raw:
        return RawBackend()
    elif mode == IsolationMode.nono:
        return NonoBackend()
    elif mode == IsolationMode.devcontainer:
        return DevContainerBackend()
    else:
        raise ValueError(f"Unknown isolation mode: {mode}")
