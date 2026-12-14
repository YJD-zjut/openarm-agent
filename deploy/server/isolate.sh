# Source only in a dedicated Bash subshell.
umask 077
export LC_ALL=C.UTF-8
unset PYTHONOPTIMIZE PYTHONINSPECT PYTHONPYCACHEPREFIX PYTHONWARNINGS GIT_DIR GIT_WORK_TREE GIT_INDEX_FILE PIP_REQUIRE_VIRTUALENV PIP_NO_INDEX PIP_CONSTRAINT PIP_REQUIREMENT PIP_NO_BINARY PIP_ONLY_BINARY PIP_EXTRA_INDEX_URL PIP_CONFIG_FILE SSL_CERT_DIR GIT_SSL_NO_VERIFY
export P=/data/vla/YJD_rua
[[ $(realpath -e "$P") == "$P" ]] || return 1
unset PYTHONPATH PYTHONHOME DISPLAY WAYLAND_DISPLAY PYTHONSTARTUP PYTHONUSERBASE
unset HTTP_PROXY HTTPS_PROXY ALL_PROXY http_proxy https_proxy all_proxy PIP_PROXY
unset PIP_TARGET PIP_PREFIX PIP_USER PIP_EXTRA_INDEX_URL PIP_FIND_LINKS PIP_TRUSTED_HOST
unset HF_TOKEN OPENAI_API_KEY GITHUB_TOKEN GH_TOKEN GIT_ASKPASS SSH_AUTH_SOCK
export PATH=/usr/bin:/bin PYTHONNOUSERSITE=1 PYTHONDONTWRITEBYTECODE=1
export HOME="$P/home" TMPDIR="$P/tmp" TMP="$P/tmp" TEMP="$P/tmp" XDG_RUNTIME_DIR="$P/runtime"
export XDG_CACHE_HOME="$P/cache" XDG_CONFIG_HOME="$P/config" XDG_DATA_HOME="$P/share" XDG_STATE_HOME="$P/state"
export GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0
export SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
export GIT_SSL_CAINFO="$SSL_CERT_FILE" REQUESTS_CA_BUNDLE="$SSL_CERT_FILE" PIP_CERT="$SSL_CERT_FILE"
export PIP_CACHE_DIR="$P/cache/pip" PIP_CONFIG_FILE=/dev/null PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_INDEX_URL=https://pypi.org/simple
export T="$P/envs/evorua" CONDA_PKGS_DIRS="$P/cache/conda" CONDA_ENVS_PATH="$P/envs"
export HF_HOME="$P/cache/hf" HF_HUB_CACHE="$P/cache/hf/hub" HF_DATASETS_CACHE="$P/cache/datasets" TRANSFORMERS_CACHE="$P/cache/hf/transformers"
export TORCH_HOME="$P/cache/torch" TORCH_EXTENSIONS_DIR="$P/cache/extensions" TRITON_CACHE_DIR="$P/cache/triton" TORCHINDUCTOR_CACHE_DIR="$P/cache/inductor"
export CUDA_CACHE_PATH="$P/cache/cuda" NUMBA_CACHE_DIR="$P/cache/numba" MPLCONFIGDIR="$P/cache/mpl" __GL_SHADER_DISK_CACHE_PATH="$P/cache/gl"
export WANDB_MODE=disabled HF_HUB_OFFLINE=1 OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
for dir in home tmp runtime cache config share state releases wheels results models input; do
  [[ $(realpath -m "$P/$dir") == "$P/$dir" ]] || return 1
  mkdir -p "$P/$dir" || return 1
done
