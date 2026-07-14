import asyncio, httpx, json, sys
sys.path.insert(0, '/app')
from config import SKOROZVON_APP_ID, SKOROZVON_APP_SECRET, SKOROZVON_USERNAME, SKOROZVON_API_KEY, SKOROZVON_OAUTH_URL

async def main():
    async with httpx.AsyncClient(base_url='https://api.skorozvon.ru') as client:
        r = await client.post(SKOROZVON_OAUTH_URL, data={
            'grant_type': 'password',
            'username': SKOROZVON_USERNAME,
            'api_key': SKOROZVON_API_KEY,
            'client_id': SKOROZVON_APP_ID,
            'client_secret': SKOROZVON_APP_SECRET,
        })
        token = r.json()['access_token']
        headers = {'Authorization': f'Bearer {token}'}

        call_id = '51442960046'
        result_id = '50000498178'

        for path in [
            f'/api/v2/calls/{call_id}/result',
            f'/api/v2/call_results/{result_id}',
            f'/api/v2/calls/{call_id}/call_result',
            f'/api/v2/calls/{call_id}/comments',
        ]:
            r2 = await client.get(path, headers=headers)
            print(f"{path} -> {r2.status_code}: {r2.text[:400]}")
            print()

asyncio.run(main())
