FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY xxl/executor .
RUN mvn -B package
FROM eclipse-temurin:17-jre-jammy AS jre
FROM python:3.12-bookworm
COPY --from=jre /opt/java/openjdk /opt/java/openjdk
ENV PATH="/opt/java/openjdk/bin:${PATH}"
COPY requirements-flights.txt /tmp/requirements-flights.txt
RUN pip install --no-cache-dir -r /tmp/requirements-flights.txt
WORKDIR /app
COPY --from=build /build/target/executor-1.jar /worker.jar
COPY tracker ./tracker
COPY config/demo.json ./config/demo.json
COPY examples ./examples
ENTRYPOINT ["java","-jar","/worker.jar"]
