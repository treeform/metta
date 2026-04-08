FROM public.ecr.aws/lambda/python:3.12

COPY . /tmp/cogamer-api
RUN pip install /tmp/cogamer-api && rm -rf /tmp/cogamer-api

CMD ["cogamer_api.api.lambda_handler.handler"]
