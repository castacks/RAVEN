#!/usr/bin/env bash
set -eo pipefail

RAVEN_ROOT="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
export RAVEN_ROOT
if [[ -f "$RAVEN_ROOT/airsim/local.env" ]]; then
  set -a
  source "$RAVEN_ROOT/airsim/local.env"
  set +a
fi
export AIRSTACK_DIR="${AIRSTACK_DIR:-${RAVEN_AIRSTACK_DIR:-$RAVEN_ROOT/AirStack}}"
export RAVEN_AIRSIM_STATE_DIR="${RAVEN_AIRSIM_STATE_DIR:-${XDG_CACHE_HOME:-$HOME/.cache}/raven/project-airsim}"
state="$RAVEN_AIRSIM_STATE_DIR"
scene="${RAVEN_AIRSIM_SCENE:-ConstructionSite}"
if [[ ! "$scene" =~ ^[A-Za-z][A-Za-z0-9_-]*$ ]]; then
  printf 'Invalid AirSim scene name %s\n' "$scene" >&2
  exit 2
fi
export RAVEN_AIRSIM_SCENE="$scene"
package_dir="$AIRSTACK_DIR/scenes/airsim/$scene"
package="${RAVEN_AIRSIM_BINARY:-$package_dir/AirStackScenes.sh}"
if [[ -z "${RAVEN_AIRSIM_BINARY:-}" && ! -x "$package" ]]; then
  if [[ -x "$package_dir/RavenScenes.sh" ]]; then
    package="$package_dir/RavenScenes.sh"
  elif [[ -x "$package_dir/RavenConstructionSite.sh" ]]; then
    package="$package_dir/RavenConstructionSite.sh"
  elif [[ "$scene" == ConstructionSite && -x "$RAVEN_ROOT/airsim/ConstructionSite/RavenConstructionSite.sh" ]]; then
    package="$RAVEN_ROOT/airsim/ConstructionSite/RavenConstructionSite.sh"
  fi
fi
support_commit=9da307630250843f940ddaa65126132ed8d15154
client_commit=be18449c8305641a6bf0d6061f8fd7f405371354
compose=(docker compose --project-directory "$AIRSTACK_DIR" --env-file "$AIRSTACK_DIR/.env"
  -f "$RAVEN_ROOT/airsim/compose.yaml")

scene_config() {
  local config
  config="$(dirname -- "$package")/raven-scene.json"
  if [[ ! -r "$config" ]]; then
    if [[ "$scene" == ConstructionSite ]]; then
      printf '%s\n' -27.262300491333008 -8.514079093933105 0.28 0.0 0.0 0.0 1.0 '0,-9.036050489632727,0'
      return
    fi
    printf 'The %s package needs %s\n' "$scene" "$config" >&2
    return 1
  fi

  python3 - "$config" "$scene" <<'PYCONFIG'
import json
import math
import sys

path, scene = sys.argv[1:]
try:
    with open(path, encoding="utf-8") as file:
        config = json.load(file)
    if config["name"] != scene:
        raise ValueError(f"this package is for {config['name']}, expected {scene}")
    position = config["spawn_xyz_m"]
    orientation = config["spawn_quaternion_xyzw"]
    offset = config.get("annotation_offset_xyz_m", [0, 0, 0])
    for values, length in ((position, 3), (orientation, 4), (offset, 3)):
        if (not isinstance(values, list) or len(values) != length
                or any(type(value) not in (int, float) or not math.isfinite(value) for value in values)):
            raise ValueError("scene coordinates must contain the expected number of finite numbers")
    if not any(orientation):
        raise ValueError("spawn quaternion must be nonzero")
except (OSError, ValueError, TypeError, KeyError) as error:
    sys.exit(f"Invalid AirSim scene metadata in {path}: {error}")
print(*position, *orientation, ",".join(map(str, offset)), sep='\n')
PYCONFIG
}

check() {
  if [[ ! -x "$package" ]]; then
    printf 'Install the %s package with ./RAVEN_setup.sh %s or place its launcher at %s\n' "$scene" "$scene" "$package" >&2
    return 1
  fi
  if [[ ! -r "$(dirname -- "$package")/iris-rig.json" || ! -r "$(dirname -- "$package")/iris.glb" ]]; then
    echo "The AirSim package must include iris-rig.json and iris.glb beside its launcher." >&2
    return 1
  fi
  if [[ ! -f "$AIRSTACK_DIR/.env" ]]; then
    echo "Initialize the AirStack submodule at $AIRSTACK_DIR." >&2
    return 1
  fi
  scene_config > /dev/null
  "${compose[@]}" config --quiet
}

stop_runtime() {
  "${compose[@]}" down
  if [[ -r "$state/unreal.pid" ]]; then
    {
      IFS= read -r sim_pid
      IFS= read -r running_package || running_package="$package"
    } < "$state/unreal.pid"
    if [[ "$sim_pid" =~ ^[0-9]+$ ]] &&
       [[ "$(ps -o pgid= -p "$sim_pid" | tr -d ' ')" == "$sim_pid" ]] &&
       [[ "$(ps -o args= -p "$sim_pid")" == *"$running_package"* ]]; then
      kill -TERM -- "-$sim_pid"
    fi
    rm -f -- "$state/unreal.pid"
  fi
}

case "${1:-}" in
  check) check;;
  scene-config) scene_config;;
  down) stop_runtime;;
  up)
    check
    mkdir -p "$state"
    if ! test -f "$state/support/config/generate_scene.py"; then
      if ! git -C "$AIRSTACK_DIR" cat-file -e "$support_commit^{commit}" 2>/dev/null; then
        git -C "$AIRSTACK_DIR" fetch origin "$support_commit"
      fi
      mkdir -p "$state/support"
      git -C "$AIRSTACK_DIR" archive "$support_commit" simulation/project-airsim |
        tar -x --strip-components=2 -C "$state/support"
    fi
    if [[ ! -d "$state/client-src/.git" ]]; then
      git clone --depth 1 --filter=blob:none --sparse --branch v1.1.0 \
        https://github.com/iamaisim/ProjectAirSim.git "$state/client-src"
      git -C "$state/client-src" sparse-checkout set --no-cone \
        /client/cpp/ /core_sim/include/ /core_sim/src/ /client/python/example_user_scripts/sim_config/ /docs/license.md
    fi
    test "$(git -C "$state/client-src" rev-parse HEAD)" = "$client_commit"
    python3 "$RAVEN_ROOT/airsim/generate_scene.py" "$state" "$(dirname -- "$package")"

    if [[ -n "${RAVEN_GPU_DRIVER_DIR:-}" ]]; then
      export LD_LIBRARY_PATH="$RAVEN_GPU_DRIVER_DIR/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
      export VK_DRIVER_FILES="$RAVEN_GPU_DRIVER_DIR/etc/nvidia_icd.json"
    fi
    if (exec 3<>/dev/tcp/127.0.0.1/8990) 2>/dev/null; then
      echo "Project AirSim port 8990 is already in use." >&2
      exit 1
    fi
    setsid "$package" -vulkan -NoSplash -NoSound -Windowed -ResX=1440 -ResY=900 \
      -RavenDebugCamera '-ExecCmds=t.MaxFPS 45' \
      "-AbsLog=$state/unreal.log" > "$state/unreal-stdout.log" 2>&1 &
    sim_pid=$!
    printf '%s\n' "$sim_pid" "$package" > "$state/unreal.pid"
    trap stop_runtime EXIT
    trap 'exit 130' INT
    trap 'exit 143' TERM
    for ((attempt=0; attempt<60; attempt++)); do
      if (exec 3<>/dev/tcp/127.0.0.1/8990) 2>/dev/null; then break; fi
      kill -0 "$sim_pid" 2>/dev/null || break
      sleep 1
    done
    if ! (exec 3<>/dev/tcp/127.0.0.1/8990) 2>/dev/null; then
      echo "Project AirSim did not start. See $state/unreal.log." >&2
      exit 1
    fi
    "${compose[@]}" up -d robot gcs
    "${compose[@]}" run --rm --no-deps bridge load
    "${compose[@]}" up -d bridge px4
    echo "Foxglove WebSocket is at ws://localhost:8765."
    wait "$sim_pid"
    ;;
  *) echo "Usage: $0 check|scene-config|up|down" >&2; exit 2;;
esac
