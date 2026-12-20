# ==============================================================================
# IMAGE AIRFLOW + JAVA + PYSPARK + LIBRARY MACHINE LEARNING
# ==============================================================================
# Dasar: image resmi Airflow 2.8.1 (Python 3.10), versi yang sama dengan proyek ETS.
FROM apache/airflow:2.8.1-python3.10

# Java dibutuhkan Spark. procps dibutuhkan script Spark untuk mengecek proses.
USER root
RUN apt-get update \
 && apt-get install -y --no-install-recommends openjdk-17-jre-headless procps \
 && ln -s "$(dirname "$(dirname "$(readlink -f "$(which java)")")")" /usr/lib/jvm/java-17 \
 && apt-get clean && rm -rf /var/lib/apt/lists/*
# Tautan di atas membuat JAVA_HOME sama di laptop Intel/AMD (amd64) maupun Mac M1/M2 (arm64)
ENV JAVA_HOME=/usr/lib/jvm/java-17

USER airflow
COPY requirements.txt /tmp/requirements.txt
# Constraint resmi Airflow mencegah library bawaan Airflow ikut ter-upgrade dan bentrok
RUN pip install --no-cache-dir "apache-airflow==2.8.1" -r /tmp/requirements.txt \
      --constraint "https://raw.githubusercontent.com/apache/airflow/constraints-2.8.1/constraints-3.10.txt"
