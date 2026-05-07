import importlib.util
import os
import platform
import sys
from pathlib import Path

from setuptools import setup

try:
    import torch
    from torch.utils.cpp_extension import BuildExtension, CppExtension, CUDAExtension
except ImportError:
    print("Error: torch not available. Please install torch first.")
    sys.exit(1)

BUILD_CONFIG_PATH = Path(__file__).with_name("build_config.py")
BUILD_CONFIG_SPEC = importlib.util.spec_from_file_location("glp_build_config", BUILD_CONFIG_PATH)
assert BUILD_CONFIG_SPEC is not None and BUILD_CONFIG_SPEC.loader is not None
build_config_module = importlib.util.module_from_spec(BUILD_CONFIG_SPEC)
BUILD_CONFIG_SPEC.loader.exec_module(build_config_module)
read_force_cuda_flag = build_config_module.read_force_cuda_flag
resolve_extension_build_config = build_config_module.resolve_extension_build_config

DEBUG = os.getenv("DEBUG", "0") == "1"

cxx_args = ["-fdiagnostics-color=always"]
nvcc_args = []

if DEBUG:
    cxx_args += ["-O0", "-g"]
    nvcc_args += ["-O0", "-g"]
else:
    cxx_args += ["-O3"]
    nvcc_args += ["-O3"]

torch_sources = ["src/glp/extensions/glp.cpp"]
torch_lib_path = os.path.join(os.path.dirname(torch.__file__), "lib")

build_config = resolve_extension_build_config(force_cuda=read_force_cuda_flag())

if build_config.build_with_cuda:
    extension_class = CUDAExtension
    torch_sources.append("src/glp/extensions/cuda/advantage.cu")
    print(f"Building glp with CUDA support (CUDA_HOME={build_config.cuda_home})")
else:
    extension_class = CppExtension
    print("Building glp with CPU-only support")
    if build_config.warning is not None:
        print(f"WARNING: {build_config.warning}")

extra_link_args = []
if platform.system() == "Darwin":
    extra_link_args.extend([f"-Wl,-rpath,{torch_lib_path}", "-Wl,-headerpad_max_install_names"])
elif platform.system() == "Linux":
    extra_link_args.extend([f"-Wl,-rpath,{torch_lib_path}", "-Wl,-rpath,$ORIGIN"])

ext_modules = [
    extension_class(
        "glp._C",
        torch_sources,
        extra_compile_args={"cxx": cxx_args, "nvcc": nvcc_args},
        extra_link_args=extra_link_args,
    ),
]

setup(
    ext_modules=ext_modules,
    cmdclass={"build_ext": BuildExtension},
)
