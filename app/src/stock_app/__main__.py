"""Start the page on this computer: python -m stock_app"""

import uvicorn

from stock_app.web import create_app

if __name__ == "__main__":
    uvicorn.run(create_app(), host="127.0.0.1", port=8123)
