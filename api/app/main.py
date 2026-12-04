from fastapi import FastAPI

app = FastAPI(
    title="Sautiva API",
    description="AI-powered customer service platform",
    version="0.1.0",
)


@app.get("/")
async def root():
    return {
        "name": "Sautiva API",
        "version": "0.1.0",
        "status": "running",
    }


@app.get("/health")
async def health():
    return {"status": "healthy"}
