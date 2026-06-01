import grpc
import os
import sys
from concurrent import futures

current_dir = os.path.dirname(os.path.abspath(__file__))  # This is 'server' directory
parent_dir = os.path.dirname(current_dir)  # This is 'src' directory
sys.path.append(os.path.join(parent_dir, 'proto/'))
sys.path.append(os.path.join(parent_dir, 'service/'))
sys.path.append(os.path.join(parent_dir, 'model/'))
sys.path.append(os.path.join(parent_dir, 'utils/'))
sys.path.append(os.path.join(parent_dir, 'interceptor/'))
sys.path.append(os.path.join(parent_dir, 'config/'))

import byova_common_pb2
import voicevirtualagent_pb2_grpc
from VirtualAgents import VirtualAgents
from AuthInterceptor import AuthInterceptor
from RequestProcessor import RequestProcessor
from StructuredLogger import log_event

PORT = int(os.environ.get('GRPC_SERVER_PORT', 8086))

class AIAgent(voicevirtualagent_pb2_grpc.VoiceVirtualAgentServicer):
    def __init__(self):
        super().__init__()
        self.ai_agent = VirtualAgents()
        self.state = dict()

    def _get_tracking_id(self, context):
        for meta_data in context.invocation_metadata():
            if meta_data.key == 'trackingid':
                return meta_data.value
        return ""

    def ListVirtualAgents(self, request, context):
        try:
            for meta_data in context.invocation_metadata():
                if meta_data.key == 'trackingid':
                    break
            response = byova_common_pb2.ListVAResponse()
            for agent in self.ai_agent.get_all_ai_agent():
                virtual_agent_info = response.virtual_agents.add()
                virtual_agent_info.virtual_agent_id = str(agent.virtual_agent_id)
                virtual_agent_info.virtual_agent_name = agent.virtual_agent_name
                virtual_agent_info.is_default = agent.is_default
            log_event("list_virtual_agents_returned", count=len(response.virtual_agents))
            return response
        except Exception as ex:
            log_event("list_virtual_agents_error", error=str(ex))
            raise

    def ProcessCallerInput(self, request_iterator, context):
        conversation_id = None
        tracking_id = self._get_tracking_id(context)
        try:
            for request in request_iterator:
                conversation_id = request.conversation_id
                if request.conversation_id not in self.state:
                    log_event(
                        "conversation_state_created",
                        conversation_id=request.conversation_id,
                        tracking_id=tracking_id,
                        virtual_agent_id=request.virtual_agent_id,
                    )
                    self.state[request.conversation_id] = RequestProcessor(request.conversation_id,
                                                                           request.virtual_agent_id, tracking_id)
                yield from self.state[request.conversation_id].process_request(request)
        except grpc.RpcError as e:
            log_event(
                "grpc_rpc_error",
                conversation_id=conversation_id,
                tracking_id=tracking_id,
                error=e.details(),
            )
        except Exception as ex:
            log_event(
                "grpc_unhandled_error",
                conversation_id=conversation_id,
                tracking_id=tracking_id,
                error=str(ex),
            )
        finally:
            if conversation_id and conversation_id in self.state:
                log_event(
                    "conversation_state_deleted",
                    conversation_id=conversation_id,
                    tracking_id=tracking_id,
                )
                self.state.pop(conversation_id, None)

def serve():
    thread_count = int(os.environ.get('worker_thread', 10))
    server = grpc.server(futures.ThreadPoolExecutor(max_workers=thread_count), interceptors=[AuthInterceptor()])
    voicevirtualagent_pb2_grpc.add_VoiceVirtualAgentServicer_to_server(AIAgent(), server)
    server.add_insecure_port(f'[::]:{PORT}')
    log_event("grpc_server_starting", port=PORT, worker_thread=thread_count)
    server.start()
    server.wait_for_termination()

if __name__ == '__main__':
    serve()
