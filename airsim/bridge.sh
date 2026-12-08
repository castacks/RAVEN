#!/usr/bin/env bash
set -eo pipefail
source /opt/ros/humble/setup.bash
cd /state
export PROJECT_AIRSIM_CLIENT_ROOT=/state/client-install

if [[ ! -x bridge-install/pas_ros_bridge/lib/pas_ros_bridge/pas_ros_bridge ]]; then
  if [[ ! -f "$PROJECT_AIRSIM_CLIENT_ROOT/lib/cmake/ProjectAirSimCppClient/ProjectAirSimCppClientConfig.cmake" ]]; then
    cmake -S client-src/client/cpp -B client-build -DCMAKE_BUILD_TYPE=Release \
      -DBUILD_TESTING=OFF -DCMAKE_POSITION_INDEPENDENT_CODE=ON \
      -DCMAKE_INSTALL_PREFIX="$PROJECT_AIRSIM_CLIENT_ROOT"
    cmake --build client-build --parallel 4
    cmake --install client-build
  fi
  MAKEFLAGS=-j3 colcon --log-base bridge-logs build --base-paths support/ros_ws/src \
    --build-base bridge-build --install-base bridge-install \
    --cmake-args -DBUILD_TESTING=OFF -DCMAKE_BUILD_TYPE=Release
fi

source bridge-install/setup.bash
if [[ "${1:-}" == load ]]; then
  exec ros2 run pas_ros_bridge pas_scene_loader --scene generated/scene_airstack.jsonc
fi
exec ros2 run pas_ros_bridge pas_ros_bridge --meta generated/airstack_meta.json
