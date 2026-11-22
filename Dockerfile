FROM ubuntu:26.04

ARG _UID=1000
ARG _GID=1000

# Match the host user so bind-mounted evidence remains writable.
RUN _install() { \
    test "${_UID}" -gt 0 && \
    apt-get update && \
    apt-get install -y --no-install-recommends python3 procps iproute2 file && \
    (getent group "${_GID}" >/dev/null || groupadd --gid "${_GID}" _agent) && \
    (getent passwd "${_UID}" >/dev/null || useradd --create-home --uid "${_UID}" --gid "${_GID}" _agent) && \
    rm -rf /var/lib/apt/lists/*; \
}; _install

USER ${_UID}:${_GID}
WORKDIR /workspace
ENV PYTHONDONTWRITEBYTECODE=1
CMD ["bash"]
