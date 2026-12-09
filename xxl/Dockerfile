FROM maven:3.9-eclipse-temurin-17 AS build
WORKDIR /build
COPY xxl/executor .
RUN mvn -B package
FROM eclipse-temurin:17-jre-jammy
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY --from=build /build/target/executor-1.jar /worker.jar
COPY tracker ./tracker
COPY config/demo.json ./config/demo.json
COPY examples ./examples
ENTRYPOINT ["java","-jar","/worker.jar"]
