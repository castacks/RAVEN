#!/bin/bash

RAVEN="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
export AIRSTACK_DIR="${RAVEN_AIRSTACK_DIR:-$RAVEN/AirStack}"
set -a; source "$AIRSTACK_DIR/.env"; set +a
if [[ -f "$RAVEN/airsim/local.env" ]]; then
  set -a; source "$RAVEN/airsim/local.env"; set +a
fi

LVLM=false
ENV_NAME=""
SIM="airsim"
DETACH=false
FLIGHT_ONLY=0
DRONE_X=""; DRONE_Y=""; DRONE_Z=""
DRONE_QX=""; DRONE_QY=""; DRONE_QZ=""; DRONE_QW=""

while [[ $# -gt 0 ]]; do
  case $1 in
    --env)  ENV_NAME="$2"; shift 2;;
    --sim)  SIM="$2"; shift 2;;
    --x)    DRONE_X="$2";  shift 2;;
    --y)    DRONE_Y="$2";  shift 2;;
    --z)    DRONE_Z="$2";  shift 2;;
    --qx)   DRONE_QX="$2"; shift 2;;
    --qy)   DRONE_QY="$2"; shift 2;;
    --qz)   DRONE_QZ="$2"; shift 2;;
    --qw)   DRONE_QW="$2"; shift 2;;
    --lvlm) LVLM=true;     shift;;
    --detach) DETACH=true; shift;;
    --flight-only) FLIGHT_ONLY=1; shift;;
    -h|--help)
      echo "Usage: ./launch_raven.sh [--sim airsim|isaac] [--env SCENE] [--x M --y M --z M] [--qx Q --qy Q --qz Q --qw Q] [--flight-only] [--lvlm] [--detach]"
      exit 0;;
    *)      echo "Unknown option: $1" >&2; exit 2;;
  esac
done

case "$SIM" in
  airsim)
    ENV_NAME=${ENV_NAME:-ConstructionSite}
    if [[ "$ENV_NAME" == RetroNeighborhood ]]; then ENV_NAME=Neighborhood; fi
    export RAVEN_AIRSIM_SCENE="$ENV_NAME"
    "$RAVEN/airsim/runtime.sh" check || exit $?
    scene_values=$("$RAVEN/airsim/runtime.sh" scene-config) || exit $?
    mapfile -t pose <<< "$scene_values"
    DRONE_X=${DRONE_X:-${pose[0]}}
    DRONE_Y=${DRONE_Y:-${pose[1]}}
    DRONE_Z=${DRONE_Z:-${pose[2]}}
    DRONE_QX=${DRONE_QX:-${pose[3]}}
    DRONE_QY=${DRONE_QY:-${pose[4]}}
    DRONE_QZ=${DRONE_QZ:-${pose[5]}}
    DRONE_QW=${DRONE_QW:-${pose[6]}}
    RAVEN_ANNOTATION_OFFSET_XYZ=${pose[7]}
    ;;
  isaac)
    ENV_NAME=${ENV_NAME:-RetroNeighborhood}
    case $ENV_NAME in
      FireAcademy)
        DRONE_X=${DRONE_X:-25.7};  DRONE_Y=${DRONE_Y:-11.5};  DRONE_Z=${DRONE_Z:-0.07}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:--0.93}; DRONE_QW=${DRONE_QW:-0.366};;
      ConstructionSite)
        DRONE_X=${DRONE_X:--30.0};  DRONE_Y=${DRONE_Y:--1.5};  DRONE_Z=${DRONE_Z:-0.07}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:-0.0}; DRONE_QW=${DRONE_QW:-1.0};;
      AbandonedFactory)
        DRONE_X=${DRONE_X:-7.57};  DRONE_Y=${DRONE_Y:--5.5};  DRONE_Z=${DRONE_Z:-0.71}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:-0.0}; DRONE_QW=${DRONE_QW:-1.0};;
      AbandonedCity)
        DRONE_X=${DRONE_X:-0.0};   DRONE_Y=${DRONE_Y:-0.0};   DRONE_Z=${DRONE_Z:-0.07}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:-0.0}; DRONE_QW=${DRONE_QW:-1.0};;
      DowntownWest)
        DRONE_X=${DRONE_X:-0.0};   DRONE_Y=${DRONE_Y:-0.0};   DRONE_Z=${DRONE_Z:-0.07}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:-0.0}; DRONE_QW=${DRONE_QW:-1.0};;
      *)
        DRONE_X=${DRONE_X:-0.0};   DRONE_Y=${DRONE_Y:-0.0};   DRONE_Z=${DRONE_Z:-0.07}
        DRONE_QX=${DRONE_QX:-0.0}; DRONE_QY=${DRONE_QY:-0.0}
        DRONE_QZ=${DRONE_QZ:-0.0}; DRONE_QW=${DRONE_QW:-1.0};;
    esac
    ;;
  *) echo "Unknown simulator: $SIM" >&2; exit 2;;
esac

annotation_scene=$ENV_NAME
if [[ "$ENV_NAME" == Neighborhood ]]; then annotation_scene=RetroNeighborhood; fi
ISAAC_SIM_SCRIPT_NAME="${annotation_scene}_Launch.py"

SESSION="raven"

export DRONE_X DRONE_Y DRONE_Z DRONE_QX DRONE_QY DRONE_QZ DRONE_QW ISAAC_SIM_SCRIPT_NAME

if ! command -v tmux &>/dev/null; then
  echo "tmux is required but not installed. Install with: sudo apt install tmux"
  exit 1
fi

if tmux has-session -t "=$SESSION" 2>/dev/null; then
  echo "RAVEN is already running. Use tmux attach -t $SESSION or ./stop_raven.sh." >&2
  exit 1
fi

if [[ "$SIM" == airsim ]]; then
  printf -v stack_cmd '%q ' env "AIRSTACK_DIR=$AIRSTACK_DIR" "RAVEN_AIRSIM_FLIGHT_ONLY=$FLIGHT_ONLY" \
    "RAVEN_AIRSIM_SCENE=$RAVEN_AIRSIM_SCENE" \
    "DRONE_X=$DRONE_X" "DRONE_Y=$DRONE_Y" "DRONE_Z=$DRONE_Z" \
    "DRONE_QX=$DRONE_QX" "DRONE_QY=$DRONE_QY" "DRONE_QZ=$DRONE_QZ" "DRONE_QW=$DRONE_QW" \
    "$RAVEN/airsim/runtime.sh" up
else
  printf -v stack_cmd 'cd %q && ' "$AIRSTACK_DIR"
  printf -v isaac_cmd '%q ' env "ISAAC_SIM_SCRIPT_NAME=$ISAAC_SIM_SCRIPT_NAME" \
    "DRONE_X=$DRONE_X" "DRONE_Y=$DRONE_Y" "DRONE_Z=$DRONE_Z" \
    "DRONE_QX=$DRONE_QX" "DRONE_QY=$DRONE_QY" "DRONE_QZ=$DRONE_QZ" "DRONE_QW=$DRONE_QW" ./airstack.sh up
  stack_cmd+="$isaac_cmd"
fi
tmux new-session -d -s "$SESSION" -n airstack
tmux send-keys -t "$SESSION:airstack" "$stack_cmd" Enter

if (( FLIGHT_ONLY == 0 )); then
# Window 2: RayFronts — start container and run mapping server directly (no manual shell step)
rayfronts_plan_topic=/robot_1/global_plan
if [[ "$SIM" == airsim ]]; then
  rayfronts_plan_topic=/robot_1/raven/global_plan
fi
gpu_options=(--gpus all --runtime=nvidia -e NVIDIA_DRIVER_CAPABILITIES=all)
if [[ -n "${RAVEN_GPU_DRIVER_DIR:-}" ]]; then
  gpu_options=(--privileged -v "$RAVEN_GPU_DRIVER_DIR:/raven-nvidia:ro" -e LD_LIBRARY_PATH=/raven-nvidia/lib)
fi
printf -v rayfronts_cmd '%q ' docker run -it --rm --name rayfronts_container "${gpu_options[@]}" --network host --ipc host \
  -e ROS_DOMAIN_ID=1 -e ROS_LOCALHOST_ONLY=1 -e RMW_IMPLEMENTATION=rmw_fastrtps_cpp \
  -e RAVEN_SIMULATOR="$SIM" -e RAVEN_GLOBAL_PLAN_TOPIC="$rayfronts_plan_topic" \
  -e RAVEN_ANNOTATION_OFFSET_XYZ="${RAVEN_ANNOTATION_OFFSET_XYZ:-0,0,0}" \
  -e ISAAC_SIM_SCRIPT_NAME="$ISAAC_SIM_SCRIPT_NAME" \
  -e DRONE_X="$DRONE_X" -e DRONE_Y="$DRONE_Y" -e DRONE_Z="$DRONE_Z" \
  -e DRONE_QX="$DRONE_QX" -e DRONE_QY="$DRONE_QY" -e DRONE_QZ="$DRONE_QZ" -e DRONE_QW="$DRONE_QW" \
  -v raven-rayfronts-models:/root/.cache \
  -v "$RAVEN/config:/workspace/raven_config:ro" \
  -v "$RAVEN/RayFronts:/workspace/RayFronts" -w /workspace/RayFronts "${RAVEN_RAYFRONTS_IMAGE:-rayfronts:desktop}" \
  bash -c 'source "/opt/ros/${ROS_DISTRO:-humble}/setup.bash" && export CMAKE_INSTALL_PREFIX=/usr/local && ./compile.sh && exec python3 -m rayfronts.mapping_server_rosnode --config-dir /workspace/raven_config --config-name raven'
tmux new-window -t "$SESSION" -n "rayfronts"
tmux send-keys -t "$SESSION:rayfronts" "$rayfronts_cmd" Enter

# Window 3: Input prompt — wait for container to be ready, then exec in
tmux new-window -t "$SESSION" -n "input"
tmux send-keys -t "$SESSION:input" "echo 'Waiting for rayfronts_container...' && until docker exec rayfronts_container true 2>/dev/null; do sleep 1; done && docker exec -it rayfronts_container bash -c 'source /opt/ros/\${ROS_DISTRO:-humble}/setup.bash && exec python3 input_prompt.py'" Enter

# Publish benchmark boxes when the selected scene has ground-truth annotations.
if [[ -f "$RAVEN/RayFronts/rayfronts/annotations/$annotation_scene.json" ]]; then
  tmux new-window -t "$SESSION" -n "annotation_viz"
  tmux send-keys -t "$SESSION:annotation_viz" "echo 'Waiting for rayfronts_container...' && until docker exec rayfronts_container true 2>/dev/null; do sleep 1; done && docker exec rayfronts_container bash -c 'source /opt/ros/\${ROS_DISTRO:-humble}/setup.bash && exec python3 annotation_viz.py'" Enter
fi

# Window 5 (optional): LVLM
if $LVLM; then
  tmux new-window -t "$SESSION" -n "lvlm"
  tmux send-keys -t "$SESSION:lvlm" "docker run -it --rm --name lvlm_container --gpus all --network host --ipc host --privileged --runtime=nvidia -e NVIDIA_DRIVER_CAPABILITIES=all -e ROS_DOMAIN_ID=1 -v $RAVEN/LVLM:/app -v $HOME/.cache/huggingface:/root/.cache/huggingface lvlm:latest bash -c 'cd /app && python3 internvl3.py'" Enter
fi
fi

# Stop window — pre-loaded, user just hits Enter when ready to shut down
tmux new-window -t "$SESSION" -n "stop"
printf -v stop_cmd '%q --sim %q' "$RAVEN/stop_raven.sh" "$SIM"
tmux send-keys -t "$SESSION:stop" "$stop_cmd"

if (( FLIGHT_ONLY == 0 )); then
  tmux select-window -t "$SESSION:input"
else
  tmux select-window -t "$SESSION:airstack"
fi

if ! "$DETACH"; then tmux attach -t "$SESSION"; fi
