# Gateway for NexaCorp Portal (8080) and the XPath Range academy (8090). The configuration is baked
# into the image, so the range needs no bind mounts. Runs as the unprivileged nginx user (uid 101).
FROM nginx:1.27-alpine
COPY services/gateway/nginx.conf /etc/nginx/nginx.conf
USER 101:101
EXPOSE 8080 8090
ENTRYPOINT ["nginx", "-g", "daemon off;"]
