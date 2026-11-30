# syntax=docker/dockerfile:1
ARG BASE_IMAGE=ubuntu:22.04
FROM ${BASE_IMAGE}
ARG BELUGA_SOURCE=beluga_sim
ARG BELUGA_UID=1000
ARG BELUGA_GID=1000
ARG BUILD_JOBS=2
SHELL ["/bin/bash", "-o", "pipefail", "-c"]
ENV DEBIAN_FRONTEND=noninteractive PYTHONUNBUFFERED=1 CCACHE_DISABLE=1 \
    HOME=/home/beluga QT_X11_NO_MITSHM=1
LABEL org.opencontainers.image.title="Beluga Float Simulator" \
      org.opencontainers.image.source="https://github.com/adhamsherif67A/3ashan-boda-myz3lsh" \
      org.beluga.uid="${BELUGA_UID}" org.beluga.gid="${BELUGA_GID}"
COPY ${BELUGA_SOURCE}/docker/install-packages.sh /usr/local/lib/beluga/install-packages.sh
RUN bash /usr/local/lib/beluga/install-packages.sh ca-certificates curl gnupg \
    && curl -fsSL https://packages.osrfoundation.org/gazebo.gpg -o /usr/share/keyrings/gazebo.gpg \
    && echo "deb [arch=$(dpkg --print-architecture) signed-by=/usr/share/keyrings/gazebo.gpg] https://packages.osrfoundation.org/gazebo/ubuntu-stable jammy main" > /etc/apt/sources.list.d/gazebo-stable.list \
    && bash /usr/local/lib/beluga/install-packages.sh gz-harmonic libgz-sim8-dev \
       libgz-plugin2-dev libgz-transport13-dev python3 python3-gz-transport13 \
       python3-gz-msgs10 python3-serial build-essential cmake pkg-config \
       libgl1-mesa-dri libegl1 libxkbcommon-x11-0 xauth \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --non-unique --gid "${BELUGA_GID}" beluga \
    && useradd --non-unique --uid "${BELUGA_UID}" --gid "${BELUGA_GID}" --create-home --shell /bin/bash beluga \
    && mkdir -p /opt/beluga \
    && chown beluga:beluga /opt/beluga
WORKDIR /opt/beluga
COPY --chown=beluga:beluga ${BELUGA_SOURCE}/ /opt/beluga/
USER beluga
RUN mkdir -p output \
    && cmake -S gazebo -B build/gazebo -DCMAKE_BUILD_TYPE=Release \
    && cmake --build build/gazebo --parallel "${BUILD_JOBS}" \
    && python3 -m unittest discover -s tests -v \
    && python3 -c "import gz.transport13, gz.msgs10.double_pb2, serial"
EXPOSE 8765/tcp 9898/udp
STOPSIGNAL SIGINT
ENTRYPOINT ["python3", "/opt/beluga/docker/entrypoint.py"]
CMD []
