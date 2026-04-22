from softmaxwt.isolation.common import IsolationBackend, IsolationMode
from softmaxwt.isolation.devcontainer import DevContainerBackend
from softmaxwt.isolation.nono import NonoBackend
from softmaxwt.isolation.raw import RawBackend


def get_isolation_backend(mode: IsolationMode) -> IsolationBackend:
    if mode == IsolationMode.raw:
        return RawBackend()
    elif mode == IsolationMode.nono:
        return NonoBackend()
    elif mode == IsolationMode.devcontainer:
        return DevContainerBackend()
    else:
        raise ValueError(f"Unknown isolation mode: {mode}")


def all_isolation_backends() -> list[IsolationBackend]:
    return [RawBackend(), NonoBackend(), DevContainerBackend()]
