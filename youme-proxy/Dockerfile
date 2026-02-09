FROM golang:1.25-alpine AS build
WORKDIR /app
COPY go.mod go.sum ./
RUN go mod download
COPY . .
RUN CGO_ENABLED=0 go build -o youme-proxy ./cmd/proxy

FROM alpine:3.21
RUN apk add --no-cache ca-certificates
COPY --from=build /app/youme-proxy /usr/local/bin/
EXPOSE 7777
ENTRYPOINT ["youme-proxy"]
