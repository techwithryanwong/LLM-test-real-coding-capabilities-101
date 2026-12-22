import http from 'node:http';
import { createApp } from './app.ts';

const port = Number(process.env.PORT ?? '8080');
const dataFile = process.env.DATA_FILE ?? './data/favorites.json';
const server = http.createServer(createApp(dataFile));
server.listen(port, () => {
  console.log(`catalog service listening on :${port} (data file: ${dataFile})`);
});
