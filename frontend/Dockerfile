FROM nginx:1.27-alpine
COPY index.html /usr/share/nginx/html/index.html
COPY styles.css /usr/share/nginx/html/styles.css
COPY app.js /usr/share/nginx/html/app.js
COPY default.conf.template /etc/nginx/templates/default.conf.template
ENV DNS_RESOLVER=127.0.0.11 USERS_UPSTREAM=users:8000 TASKS_UPSTREAM=tasks:8000
