FROM dashboard-mini-backend:sec13f-independent-api-20261208
COPY backend/app /app/app
COPY frontend/src/lib/beta/api-policy.json /app/app/beta_api_policy.json
RUN chmod -R a+rX /app/app && useradd --system --home /tmp member
USER member
ENTRYPOINT ["python","-m","uvicorn"]
