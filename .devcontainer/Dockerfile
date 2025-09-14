FROM python:3.11-slim

# Set the working directory
WORKDIR /workspaces/geo-osint

# Copy and install system dependencies
COPY .devcontainer/packages.txt .
RUN apt-get -y update && \
    apt-get -y upgrade && \
    apt-get -y dist-upgrade && \
    xargs -a packages.txt apt-get install -y

# Copy and install Python dependencies
COPY .devcontainer/requirements.txt .
RUN --mount=type=cache,target=/root/.cache/pip \
    pip3 install -r requirements.txt


RUN apt-get update && playwright install-deps

# Copy the application code
COPY . .

# Create the user and group before setting permissions
ENV USER=dock
ENV GROUP=sudo
RUN useradd -ms /bin/bash ${USER} && \
    usermod -aG ${GROUP} ${USER}

# Ensure the data directory exists and set permissions
RUN mkdir -p /workspaces/geo-osint/data && \
    chown -R ${USER}:${GROUP} /workspaces/geo-osint/data


# Set the PYTHONPATH environment variable
ENV PYTHONPATH $PYTHONPATH:"/workspaces/geo_osint"

# Set the SERVER_HOST environment variable
ENV SERVER_HOST=0.0.0.0

# Clean up
USER root
RUN apt-get autoremove -y && \
    apt-get autoclean -y && \
    rm -rf /var/lib/apt/lists/*

# Final user
USER ${USER}