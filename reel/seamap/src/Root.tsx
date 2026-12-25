import React from 'react';import {Composition} from 'remotion';import {SeaMap,MAP_LEN} from './SeaMap';
export const Root:React.FC=()=><Composition id="map" component={SeaMap} fps={30} width={1080} height={1920} durationInFrames={MAP_LEN}/>;
