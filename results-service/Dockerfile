FROM golang:1.22 AS build
ENV CGO_ENABLED=0
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
RUN mkdir /data
COPY . .
RUN go build -o /server ./cmd/server

FROM gcr.io/distroless/static-debian12:nonroot AS final
COPY --from=build --chown=nonroot:nonroot /data /data
ENV DB_PATH=/data/results.db
COPY --from=build /server /server
EXPOSE 8080/tcp
ENTRYPOINT ["/server"]