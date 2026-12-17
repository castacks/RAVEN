<p align="center">
<h1 align="center">RAVEN: Resilient Aerial Navigation via Open-Set Semantic Memory and Behavior Adaptation</h1>
<h3 class="is-size-5 has-text-weight-bold" style="color: orange;" align="center">
    IEEE International Conference on Robotics and Automation (ICRA) 2026
    <br>
    (Oral Presentation)
</h3>
<p align="center">
    <a href="https://seungchan-kim.github.io" target="_blank"><strong>Seungchan Kim</strong></a><sup>1</sup>
    ·
    <a href="https://oasisartisan.github.io" target="_blank"><strong>Omar Alama</strong></a><sup>1</sup>
    ·
    <a href="https://scholar.google.com/citations?user=91gM0vQAAAAJ&hl=en&oi=ao"><strong>Dmytro Kurdydyk</strong></a><sup>2</sup>
    ·
    <a href="https://theairlab.org/team/johnk/"><strong>John Keller</strong></a><sup>1</sup>
    <br>
    <a href="https://nik-v9.github.io/" target="_blank"><strong>Nikhil Keetha</strong></a><sup>1</sup>
    ·
    <a href="https://theairlab.org/team/wenshan/" target="_blank"><strong>Wenshan Wang</strong></a><sup>1</sup>
    ·
    <a href="https://talkingtorobots.com/yonatanbisk.html" target="_blank"><strong>Yonatan Bisk</strong></a><sup>1</sup>
    ·
    <a href="https://theairlab.org/team/sebastian/" target="_blank"><strong>Sebastian Scherer</strong></a><sup>1</sup>
    <br>
    <sup>1</sup>Carnegie Mellon University &nbsp;&nbsp; <sup>2</sup>Davidson College
  </p>
</p>
  <h3 align="center"><a href="https://arxiv.org/pdf/2509.23563">Paper</a> | <a href="https://raven-semantic.github.io/">Project Page</a> | <a href="https://youtu.be/slLuZv3-zIs">Video</a></h3>
  <div align="center"></div>
<p align="center">
  <img src="figs/raven-intro.png" alt="RAVEN Overview" width="100%">
</p>

## Citation

If you find this code, dataset, or paper useful, please consider citing our work:

```bibtex
@inproceedings{kim2026raven,
  title={Raven: Resilient aerial navigation via open-set semantic memory and behavior adaptation},
  author={Kim, Seungchan and Alama, Omar and Kurdydyk, Dmytro and Keller, John and Keetha, Nikhil and Wang, Wenshan and Bisk, Yonatan and Scherer, Sebastian},
  booktitle={2026 IEEE International Conference on Robotics and Automation (ICRA)},
  pages={3808--3815},
  year={2026},
  organization={IEEE}
}
```

## Table of Contents

- [News/Release](#newsrelease)
- [Understanding Code Pipeline Structure](#understanding-code-pipeline-structure)
- [Setup](#setup)
- [Run RAVEN](#run-raven)
- [Environments](#environments)

## News/Release
- 01/31/2026: RAVEN was accepted to IEEE ICRA 2026!
- 10/25/2025: RAVEN was presented at IROS 2025 Active Perception Workshop, and received Outstanding Best Paper Award Finalist!
- 09/28/2025: arXiv paper is uploaded. Stay tuned for code release!

## Understanding Code Pipeline Structure

RayFronts serves as a perception and representation backbone of RAVEN. 

AirStack connects the simulator to the autonomy stack and handles sensors, global and local planning, and collision avoidance.


    +-------------+  Interface    +-------------------+    Sensor Topics    +-------------------+
    |   AirSim    | ----------->  |     AirStack      | ------------------> |     RayFronts     |
    | Simulation  |               |  Autonomy Stack   |                     | Perception & Map  |
    +-------------+               |-------------------|                     |-------------------|
                                  | - Sim interface   |                     | - 3D Mapping      |
                                  | - Sensor drivers  |                     | - Representation  |
                                  | - Global planner  | <-------------------| - Semantic logic  |
                                  | - Local planner   |   Global Waypoints  | - Behavior Tree   |
                                  | - Collision avoid |                     |                   |
                                  +-------------------+                     +-------------------+ 

## Setup

Use an x86-64 Linux machine with an NVIDIA GPU and a graphical desktop.
Install Docker Engine with the Compose plugin and configure the NVIDIA
Container Toolkit. Install Foxglove Desktop to visualize the simulation and
send flight and search commands. [Docker installation](https://docs.docker.com/engine/install/ubuntu/) · [NVIDIA Container Toolkit](https://docs.nvidia.com/datacenter/cloud-native/container-toolkit/latest/install-guide.html) · [Foxglove Desktop](https://foxglove.dev/download)

For automatic scene downloads, use Python 3.10–3.12 and install Git, tmux, and
7-Zip. On Ubuntu, install the command-line tools and clone RAVEN.

```bash
sudo apt install git tmux p7zip-full
git clone --recurse-submodules https://github.com/castacks/RAVEN.git
cd RAVEN
```

### Install an environment

```bash
./RAVEN_setup.sh
```

Setup downloads the ConstructionSite package from
`omniverse://airlab-nucleus.andrew.cmu.edu:443/Public/AirStack/Stages/airsim/`
using the public guest account. Packages are installed under
`AirStack/scenes/airsim/`. The NVIDIA client is cached after the first run.

Pass a scene name to install a benchmark environment, or use
`--all-scenes` to download all ten.

```bash
./RAVEN_setup.sh FireAcademy
./RAVEN_setup.sh --all-scenes
```

<details>
<summary>Manual scene download</summary>

1. Open Nucleus Navigator in a browser and sign in with username `guest` and
   password `guest`. [AirLab Nucleus Navigator](https://airlab-nucleus.andrew.cmu.edu/omni/web3/)
2. Browse to `Public/AirStack/Stages/airsim/`. Select the scene folder and use
   **Download** to save a ZIP. If the scene is listed as a ZIP file, download
   that file. [Nucleus Navigator download guide](https://docs.omniverse.nvidia.com/nucleus/latest/config-and-info/navigator_v3.html)
3. Extract the package so its launcher is directly inside
   `AirStack/scenes/airsim/<Scene>/`. Use `Neighborhood` for the
   RetroNeighborhood package folder.

   A ConstructionSite installation has this structure.

   ```text
   AirStack/scenes/airsim/ConstructionSite/
     AirStackScenes.sh
     AirStackScenes/
     Engine/
     iris-rig.json
     iris.glb
     raven-scene.json
   ```

4. Make the launcher and simulator executable from the RAVEN directory.

   ```bash
   chmod +x AirStack/scenes/airsim/ConstructionSite/AirStackScenes.sh \
     AirStack/scenes/airsim/ConstructionSite/AirStackScenes/Binaries/Linux/AirStackScenes
   ```

</details>

### Build the RayFronts image

```bash
docker build -f RayFronts/docker/desktop.Dockerfile -t rayfronts:desktop RayFronts
```

For LVLM-guided behavior and the FPV+LVLM baseline, install LVLM before running
with `--lvlm`. [LVLM setup](https://github.com/seungchan-kim/LVLM/blob/main/README.md)

## Run RAVEN

Start the benchmark with ConstructionSite, or select an installed environment
with `--env`.

```bash
./launch_raven.sh
```

To start the simulator and flight stack for a sensor check, run
`./launch_raven.sh --flight-only`. The launcher opens a tmux session named
`raven`. Detach with `Ctrl+B` then `D`, or reconnect with
`tmux attach -t raven`.

### Mapper and navigation settings

The launcher loads [config/raven.yaml](config/raven.yaml) for both AirSim and
Isaac Sim. It uses 0.5 m voxels, a 30 m depth limit, 20° ray bins and up to
100 sampled rays per frame. The mapper logs the active mode, current maximum
target softmax scores for voxels and rays, and the largest connected voxel
count against the required minimum. A score of `--` means no current data.

A voxel goal needs at least 5 connected voxels above 0.70. Ray candidates
must score above 0.60 and pass the forward projection check. RAVEN follows
the selected path even if a score falls, until arrival, a target change,
or a valid higher-priority path. Priority runs from voxel to ray to LVLM
to frontier. A voxel visit requires an overlapping detection on arrival.

### Connect Foxglove

1. Run `./airsim/foxglove/package.sh` and open the generated
   `raven-robot-tasks.foxe` file in Foxglove Desktop.
2. Connect to `ws://localhost:8765` and import the benchmark layout.
   [Foxglove layout](airsim/foxglove/airstack_default_raven.json)
3. In **Robot Tasks**, select **Takeoff**. After takeoff, enter a comma-separated
   list of labels under **Semantic Search** and start the search. AirStack
   begins following the plan when RAVEN publishes a waypoint.

The AirStack Scenes window opens with a visible cursor. Hold the right mouse
button and drag to look around. Use WASD to move and scroll to change speed.
Release the mouse button or press Escape to free the cursor.

Stop the simulation from the RAVEN directory.

```bash
./stop_raven.sh
```

## Environments

The examples below cover the environments with RAVEN ground-truth annotations.
The Nucleus folder also contains environments for use with AirStack.

```bash
./launch_raven.sh --env AbandonedCity
./launch_raven.sh --env AbandonedFactory
./launch_raven.sh --env ConstructionSite
./launch_raven.sh --env DowntownWest
./launch_raven.sh --env FireAcademy
./launch_raven.sh --env MilitaryBase
./launch_raven.sh --env ModernCityDowntown
./launch_raven.sh --env RetroNeighborhood
./launch_raven.sh --env Shipyard
./launch_raven.sh --env SnowyVillage
```

The launcher reads the spawn pose, annotation alignment, and Iris sensor mounts
from the selected package. Use `--x`, `--y`, `--z`, `--qx`, `--qy`, `--qz`,
and `--qw` to override the initial pose.
