/**
 * Repeater Bot - Webhook fanout service
 * 
 * Receives webhook messages on source webhook URL and forwards them to configured destination webhooks.
 * This is NOT a Discord bot - it's an HTTP server that acts as a webhook repeater.
 * 
 * Flow:
 * 1. relay-client.js sends message to source webhook (hosted by this server)
 * 2. This server receives it at POST /webhook/{sourceWebhookId}
 * 3. Looks up all destinations for that source webhook
 * 4. Forwards the message to each destination webhook
 */

const path = require('path');
require('dotenv').config({ path: path.resolve(__dirname, '../.env') });

const axios = require('axios');
const express = require('express');
const app = express();

const API_BASE_URL = process.env.REPEATER_API_BASE_URL || 'http://172.17.0.1:8000';
const HTTP_PORT = process.env.REPEATER_HTTP_PORT || 3100;

app.use(express.json({ limit: '50mb' }));

let repeaterMappings = new Map(); // sourceWebhookId -> [destinations]

/**
 * Fetch all repeater mappings from Django
 */
async function fetchMappings() {
  const url = `${API_BASE_URL}/relay/api/repeater/mappings/`;
  try {
    const response = await axios.get(url);
    return response.data.mappings || [];
  } catch (error) {
    console.error(`Failed to fetch mappings from ${url}:`, error.message);
    return [];
  }
}

/**
 * Build in-memory mapping: sourceWebhookId -> [destinationConfigs]
 */
function setMappings(mappings) {
  repeaterMappings.clear();
  
  console.log(`\n=== Loading ${mappings.length} repeater mappings ===`);
  
  mappings.forEach((mapping) => {
    const sourceId = mapping.sourceWebhookId;
    const destinations = repeaterMappings.get(sourceId) || [];
    
    destinations.push({
      id: mapping.id,
      webhookUrl: mapping.destinationWebhookUrl,
      destinationName: mapping.destinationName,
      destinationWebhookId: mapping.destinationWebhookId,
    });
    
    repeaterMappings.set(sourceId, destinations);
    
    console.log(`Mapping ${mapping.id}:`);
    console.log(`  Source Webhook ID: ${sourceId}`);
    console.log(`  Source Name: ${mapping.sourceName || '(unnamed)'}`);
    console.log(`  → Destination Webhook ID: ${mapping.destinationWebhookId}`);
    console.log(`  → Destination Name: ${mapping.destinationName || '(unnamed)'}`);
  });
  
  console.log(`\nTotal source webhooks: ${repeaterMappings.size}`);
  console.log('==================\n');
}

/**
 * Refresh mappings periodically
 */
async function refreshMappings() {
  try {
    const mappings = await fetchMappings();
    setMappings(mappings);
  } catch (error) {
    console.error('Failed to refresh mappings:', error.message);
  }
}

/**
 * POST /webhook/:sourceWebhookId
 * Receives a webhook message and forwards to all configured destinations
 */
app.post('/webhook/:sourceWebhookId', async (req, res) => {
  const sourceWebhookId = req.params.sourceWebhookId;
  const payload = req.body;
  
  console.log(`\n[WEBHOOK RECEIVED] Source ID: ${sourceWebhookId}`);
  console.log(`  Content: ${payload.content?.slice(0, 80) || '(no content)'}`);
  console.log(`  Username: ${payload.username}`);
  
  const destinations = repeaterMappings.get(sourceWebhookId);
  
  if (!destinations || destinations.length === 0) {
    console.log(`  ❌ No destinations configured for this source`);
    console.log(`  Available source IDs: ${Array.from(repeaterMappings.keys()).join(', ') || '(none)'}`);
    return res.status(404).json({ 
      success: false, 
      error: 'No destinations configured for this source webhook',
      availableSources: Array.from(repeaterMappings.keys())
    });
  }
  
  console.log(`  ✅ Found ${destinations.length} destination(s)`);
  
  // Forward to all destinations
  const results = [];
  for (const dest of destinations) {
    try {
      const webhookUrl = `${dest.webhookUrl}?wait=true`;
      console.log(`  → Forwarding to ${dest.destinationName || dest.destinationWebhookId}...`);
      
      const response = await axios.post(webhookUrl, payload, {
        headers: { 'Content-Type': 'application/json' },
        timeout: 10000
      });
      
      results.push({
        mappingId: dest.id,
        destination: dest.destinationWebhookId,
        success: true,
        messageId: response.data?.id
      });
      
      console.log(`    ✓ Success (message ID: ${response.data?.id})`);
      
      // Update stats in Django
      try {
        await axios.post(`${API_BASE_URL}/relay/api/repeater/webhook/`, 
          { mapping_id: dest.id },
          { timeout: 5000 }
        );
      } catch (statsError) {
        console.log(`    (Note: Could not update stats in Django: ${statsError.message})`);
      }
      
    } catch (error) {
      results.push({
        mappingId: dest.id,
        destination: dest.destinationWebhookId,
        success: false,
        error: error.message
      });
      console.log(`    ✗ Failed: ${error.message}`);
    }
  }
  
  const successCount = results.filter(r => r.success).length;
  res.json({ 
    success: true, 
    forwarded: successCount,
    total: results.length,
    results 
  });
});

/**
 * GET /health
 * Health check endpoint
 */
app.get('/health', (req, res) => {
  res.json({
    status: 'running',
    timestamp: new Date().toISOString(),
    sources: repeaterMappings.size,
    totalDestinations: Array.from(repeaterMappings.values()).reduce((sum, dests) => sum + dests.length, 0),
    mappings: Array.from(repeaterMappings.entries()).map(([sourceId, dests]) => ({
      sourceId,
      destinationCount: dests.length
    }))
  });
});

/**
 * GET /mappings
 * List all mappings (for debugging)
 */
app.get('/mappings', (req, res) => {
  const mappingList = [];
  repeaterMappings.forEach((dests, sourceId) => {
    dests.forEach(dest => {
      mappingList.push({
        sourceWebhookId: sourceId,
        destinationWebhookId: dest.destinationWebhookId,
        destinationName: dest.destinationName,
        mappingId: dest.id
      });
    });
  });
  res.json({ mappings: mappingList, total: mappingList.length });
});

/**
 * Startup
 */
app.listen(HTTP_PORT, '0.0.0.0', async () => {
  console.log(`\n🚀 Repeater Bot starting...`);
  console.log(`📍 HTTP server listening on 0.0.0.0:${HTTP_PORT}`);
  console.log(`📋 API Base URL: ${API_BASE_URL}`);
  
  // Initial mapping load
  await refreshMappings();
  
  // Refresh mappings every 30 seconds
  setInterval(refreshMappings, 30000);
  
  console.log(`\n📡 Ready to receive webhook messages!`);
  console.log(`   Send POST to: http://host.docker.internal:${HTTP_PORT}/webhook/{sourceWebhookId}`);
  console.log(`   Check health: http://host.docker.internal:${HTTP_PORT}/health`);
  console.log(`   List mappings: http://host.docker.internal:${HTTP_PORT}/mappings\n`);
});

// Graceful shutdown
process.on('SIGTERM', () => {
  console.log('\nReceived SIGTERM - shutting down gracefully');
  process.exit(0);
});

process.on('SIGINT', () => {
  console.log('\nReceived SIGINT - shutting down gracefully');
  process.exit(0);
});
