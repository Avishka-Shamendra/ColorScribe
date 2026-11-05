from fastapi import APIRouter, Body, HTTPException

router = APIRouter(prefix='/api')


@router.get('/health')
def health():
    return {'status': 'ok'}


@router.post('/colorize', responses={501: {'description': 'Not implemented'}})
def colorize(payload: dict = Body(...)):
    # Add colorization here.
    raise HTTPException(status_code=501, detail='Colorization is not available yet.')


@router.post('/download', responses={501: {'description': 'Not implemented'}})
def download(payload: dict = Body(...)):
    # Add PNG export here.
    raise HTTPException(status_code=501, detail='PNG download is not available yet.')
